"""The bootstrap run, in the order the pieces need each other.

Garage first, because Forgejo needs an S3 key in its environment before it
starts or it would store the first LFS objects on local disk and only move to
Garage after a restart. Forgejo next, then the proxy, because Forgejo's
sign-in pages are reached through it.

Every step checks before it creates, and .env is rewritten after each one, so an
interrupted run can be resumed by running it again.

After the accounts and the OAuth application, and before the proxy lets
anyone sign up, the orgs `actions` and `forgejo` get the copies of the
actions every job uses, each `main` at its pin (actions.py). Then the forge
gets the platform org and its package store. The platform makes no
workflows: an organiser picks or makes one for each task, and a
development stack's seed makes its own through the API (devseed). The
grading machines' slot sizes, from machine/slots.json, the one table of
them, which a machine's setup reads too, go into .env: the forge plans each
exec job into one of them.

On a development stack, the one whose compose files include compose.dev.yaml,
bootstrap also registers the two runners that overlay runs at Forgejo,
writes their ids, tokens and labels to .env, each label naming exec's image
by its digest in the image manifest (images.py), and brings them up to it.

Garage holds Forgejo's bucket, FORGEJO_LFS_BUCKET, with every file a person
uploads, and the backend's two, UNICON_BUCKETS. Nothing a browser sends
goes into a bucket the platform signs for: it goes through the upload door
into Forgejo's own.

GENERATORS lists every key .env holds that is generated here rather than
discovered from a service. A key already carrying a value is left alone.

UNLOCKS names, for each generated secret that data on disk depends on, the
volume that data lives in: Forgejo's four secrets decrypt and sign what is in
forgejo-data, the backend's token key decrypts the credentials in
postgres-data, and Garage's RPC secret is what the node in garage-meta was
formed with. A run that finds one of those keys missing while its volume is
still on the machine stops, because a fresh value would not be a fresh start:
it would leave data nothing can read. The other generated values are
re-applied on every run or only invalidate what can be made again, so a
missing one is simply generated. Volume names are the compose project's
name, then the volume name.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Callable, Collection
from pathlib import Path
from urllib.parse import urlparse

import httpx

from bootstrap import (
    actions,
    envfile,
    images,
    postgres,
    runners,
    secret_values,
)
from bootstrap.compose import Compose, ComposeFailed
from bootstrap.forgejo import Forgejo, ForgejoError, OAuthApplication
from bootstrap.garage import Garage, GarageError
from bootstrap.platform_repos import PLATFORM_ORG, PlatformRepos
from bootstrap.readiness import NotReady, wait_for
from bootstrap.summary import Summary

BACKEND_ACCOUNT = "unicon-backend"

FORGEJO_LFS_BUCKET = "forgejo-lfs"
RESULTS_BUCKET = "unicon-results"
UPLOADS_BUCKET = "unicon-uploads"
UNICON_BUCKETS = (RESULTS_BUCKET, UPLOADS_BUCKET)

DEVELOPMENT_OVERLAY = "compose.dev.yaml"
SLOT_TABLE = Path("machine") / "slots.json"
LIVE_STREAMS_CEILING = 65535
"""The most connections nginx's `limit_conn` takes for a cap."""

GRADING_SERVICES = ("forge-host", "runner-base", "runner-exec")

UNLOCKS: dict[str, str] = {
    "FORGEJO_SECRET_KEY": "forgejo-data",
    "FORGEJO_INTERNAL_TOKEN": "forgejo-data",
    "FORGEJO_OAUTH2_JWT_SECRET": "forgejo-data",
    "FORGEJO_LFS_JWT_SECRET": "forgejo-data",
    "UNICON_TOKEN_ENCRYPTION_KEY": "postgres-data",
    "GARAGE_RPC_SECRET": "garage-meta",
}

GENERATORS: dict[str, Callable[[], str]] = {
    "POSTGRES_SUPERUSER_PASSWORD": secret_values.password,
    "FORGEJO_DB_PASSWORD": secret_values.password,
    "UNICON_DB_PASSWORD": secret_values.password,
    "FORGEJO_SECRET_KEY": secret_values.forgejo_secret_key,
    "FORGEJO_INTERNAL_TOKEN": secret_values.opaque_token,
    "FORGEJO_OAUTH2_JWT_SECRET": secret_values.forgejo_jwt_secret,
    "FORGEJO_LFS_JWT_SECRET": secret_values.forgejo_jwt_secret,
    "FORGEJO_BACKEND_PASSWORD": secret_values.password,
    "GARAGE_RPC_SECRET": secret_values.garage_rpc_secret,
    "GARAGE_ADMIN_TOKEN": secret_values.opaque_token,
    "UNICON_SESSION_SIGNING_KEY": secret_values.key_32_bytes,
    "UNICON_TOKEN_ENCRYPTION_KEY": secret_values.key_32_bytes,
}


class LostEnvironment(Exception):
    """A secret is gone from .env while the volume it unlocks is still on the
    machine.
    """


def main(argv: list[str] | None = None) -> int:
    options = _parse_arguments(argv)
    template = options.directory / ".env.example"
    env_path = options.directory / ".env"
    compose = Compose(options.directory, options.file)
    development = is_development(options.file)

    summary = Summary()
    values: dict[str, str] = {}

    try:
        previous = envfile.load(env_path)
        _refuse_to_regenerate_over_existing_data(compose, env_path, previous)
        values = _starting_values(template, previous)

        _generate_missing_secrets(values, summary)
        _derive_values(values, development=development)
        values["UNICON_SLOT_SIZES"] = slot_sizes(options.directory / SLOT_TABLE)
        if development:
            manifest = images.load(images.choose(options.directory, options.images))
            print(f"images from {manifest.path.name}")
            values.update(runners.labels(manifest.exec, options.directory / SLOT_TABLE))
        relabelled = runners.relabelled(previous, values)
        envfile.write(env_path, template, values)

        _start_storage(compose, values, summary)
        envfile.write(env_path, template, values)

        _start_forgejo(compose, values, summary)
        envfile.write(env_path, template, values)

        _copy_actions(compose, values, summary)

        _seed_platform(compose, values, summary)

        compose.up("proxy")
        if development:
            _register_dev_runners(compose, values, summary)
            envfile.write(env_path, template, values)

        recreate_changed(compose, "backend")
        if development:
            recreate_changed(compose, *GRADING_SERVICES, force=relabelled)
    except (
        ComposeFailed,
        envfile.MissingTemplate,
        ForgejoError,
        GarageError,
        LostEnvironment,
        NotReady,
        ValueError,
        OSError,
        httpx.HTTPError,
    ) as failure:
        print(f"bootstrap failed: {failure}")
        return 1

    print(f"\nwrote {env_path}")
    for line in summary.lines():
        print(line)
    print(f"\napp      {values['UNICON_PUBLIC_URL']}")
    print(f"forgejo  {values['FORGEJO_PUBLIC_URL']}")
    return 0


def _parse_arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="bootstrap",
        description="Prepare a Unicon stack and write deploy/.env.",
    )
    parser.add_argument(
        "-f",
        "--file",
        action="append",
        default=None,
        help="compose file, repeatable. Default: compose.yaml and compose.dev.yaml",
    )
    parser.add_argument(
        "--directory",
        type=Path,
        default=Path.cwd(),
        help="the deploy directory. Default: the working directory",
    )
    parser.add_argument(
        "--images",
        type=Path,
        default=None,
        help=(
            f"the image manifest the dev runners' labels name. Default: "
            f"{images.LOCAL_MANIFEST} when a local build wrote it, otherwise "
            f"{images.RELEASE_MANIFEST}"
        ),
    )
    options = parser.parse_args(argv)
    if options.file is None:
        options.file = ["compose.yaml", "compose.dev.yaml"]
    if options.images is not None and not is_development(options.file):
        parser.error(
            "--images names the dev runners' images, and only a "
            "development stack has them"
        )
    return options


def is_development(files: list[str]) -> bool:
    """Whether the compose files are a development stack's: the dev overlay
    is one of them.
    """
    return any(Path(file).name == DEVELOPMENT_OVERLAY for file in files)


def _refuse_to_regenerate_over_existing_data(
    compose: Compose, env_path: Path, previous: dict[str, str]
) -> None:
    """Stop rather than generate a secret again for data that exists.

    Fresh secrets over a surviving volume are not a fresh start. Forgejo's
    SECRET_KEY decrypts what is already in its database and a new one cannot
    read any of it; the run would look like it succeeded and leave an instance
    whose stored OAuth secrets and two-factor seeds are gone. The check is per
    key, so a .env that is present but has lost one line, or is empty, is
    caught the same as a .env that is gone.
    """
    lost = [key for key in UNLOCKS if not previous.get(key)]
    if not lost:
        return
    project = compose.project()
    kept: dict[str, bool] = {}
    for key in lost:
        volume = UNLOCKS[key]
        if volume not in kept:
            kept[volume] = compose.volume_exists(f"{project}_{volume}")
        if kept[volume]:
            raise LostEnvironment(
                f"{key} is missing from {env_path} but the volume "
                f"{project}_{volume} is still here. That volume holds "
                "data only that secret can read, and the secret cannot be "
                "generated again. Either put a backed-up .env back and run "
                "this again, or remove the stack's volumes with "
                "docker compose down -v and start from empty."
            )


def _starting_values(template: Path, previous: dict[str, str]) -> dict[str, str]:
    """Template defaults, overridden by anything a previous run already wrote."""
    values = {k: v for k, v in envfile.defaults(template).items() if v}
    values.update({k: v for k, v in previous.items() if v})
    return values


def _derive_values(values: dict[str, str], *, development: bool) -> None:
    """Values that are a restatement of another one, recomputed every run.

    They are written with the generated secrets rather than at the end, so an
    interrupted run still leaves a .env the services can start from.

    FORGEJO_DOMAIN follows FORGEJO_PUBLIC_URL, because Forgejo puts DOMAIN in
    clone URLs and mail, and a value set twice drifts; so does
    FORGEJO_PUBLIC_PORT, where the development stack's runners reach it.
    MAIL_ENABLED follows MAIL_SMTP_ADDR, so Forgejo's mailer is on exactly
    when there is a server to send through, and MAIL_PROTOCOL follows
    MAIL_SMTP_PORT, so the mail is always encrypted: TLS from the start on
    465, STARTTLS required on any other port.

    SIGN_UP_OPEN is the one switch for people making their own accounts, and
    the two settings that carry it out follow from it:
    FORGEJO_DISABLE_REGISTRATION, which makes Forgejo take or refuse a
    sign-up, and UNICON_FORGE_REGISTRATION_OPEN, which decides whether the
    landing page offers Create account. Set apart, one could say open while
    the other said closed. FORGEJO_REFRESH_TOKEN_HOURS follows
    UNICON_SESSION_HARD_TTL for the same reason: a Unicon session that
    outlives the Forgejo refresh token behind it can no longer act for the
    person, so the two are one length of time, in Forgejo's unit.
    """
    public_url = values["FORGEJO_PUBLIC_URL"]
    host = urlparse(public_url).hostname
    if not host:
        raise ValueError(f"FORGEJO_PUBLIC_URL has no host: {public_url}")
    values["FORGEJO_DOMAIN"] = host
    values["FORGEJO_PUBLIC_PORT"] = str(
        urlparse(public_url).port or (443 if public_url.startswith("https:") else 80)
    )
    values["MAIL_ENABLED"] = "true" if values.get("MAIL_SMTP_ADDR") else "false"
    values["MAIL_PROTOCOL"] = (
        "smtps" if values.get("MAIL_SMTP_PORT") == "465" else "smtp+starttls"
    )
    open_sign_up = sign_up_open(values, development=development)
    values["UNICON_FORGE_REGISTRATION_OPEN"] = "true" if open_sign_up else "false"
    values["FORGEJO_DISABLE_REGISTRATION"] = "false" if open_sign_up else "true"
    values["FORGEJO_REFRESH_TOKEN_HOURS"] = refresh_token_hours(values)
    refuse_sign_up_without_mail(values, development=development)
    refuse_mail_without_sender(values)
    refuse_bad_stream_caps(values)


def slot_sizes(table: Path) -> str:
    """UNICON_SLOT_SIZES, the forge's copy of the slot sizes in `table`,
    `<name>:<cores>:<memory MB>` comma separated in the table's order."""
    sizes = json.loads(table.read_text())
    return ",".join(
        f"{name}:{size['cores']}:{size['memory_mb']}" for name, size in sizes.items()
    )


def sign_up_open(values: dict[str, str], *, development: bool) -> bool:
    """Whether SIGN_UP_OPEN opens sign-up. Empty means closed, except on a
    development stack, where the dev overlay sends every mail to Mailpit and
    sign-up is how a developer makes an account.
    """
    switch = values.get("SIGN_UP_OPEN", "")
    if switch not in ("", "true", "false"):
        raise ValueError(
            f"SIGN_UP_OPEN is {switch!r}. It is true, false, or empty for closed "
            "(open on a development stack)."
        )
    return switch == "true" or (switch == "" and development)


def refresh_token_hours(values: dict[str, str]) -> str:
    """UNICON_SESSION_HARD_TTL in whole hours, rounded up, so the refresh
    token never runs out before the session does.
    """
    given = values.get("UNICON_SESSION_HARD_TTL", "")
    seconds = int(given) if given.isdigit() else 0
    if seconds <= 0:
        raise ValueError(
            f"UNICON_SESSION_HARD_TTL is {given!r}. It is how long a session "
            "lives, in seconds, and has to be a whole number above zero."
        )
    return str(-(-seconds // 3600))


def refuse_sign_up_without_mail(values: dict[str, str], *, development: bool) -> None:
    """Stop when sign-up is open and there is no mail server. Forgejo turns
    its address confirmation off without a word when it cannot send mail, and
    a contest's email_pattern would then let in anyone who types an address.
    A development stack has Mailpit, which the dev overlay names itself.
    """
    if (
        values.get("UNICON_FORGE_REGISTRATION_OPEN") == "true"
        and not development
        and not values.get("MAIL_SMTP_ADDR")
    ):
        raise ValueError(
            "SIGN_UP_OPEN is true but MAIL_SMTP_ADDR is empty. People who sign "
            "themselves up confirm their address by mail, and without a mail "
            "server Forgejo would confirm nobody. Set the MAIL_* values in .env, "
            "or keep sign-up closed."
        )


def refuse_mail_without_sender(values: dict[str, str]) -> None:
    """Stop when a mail server is named without a sender or with a port that
    is not a number. The backend refuses to start on either, and with it
    every page, where Forgejo would only log it.
    """
    if not values.get("MAIL_SMTP_ADDR"):
        return
    if not values.get("MAIL_FROM", "").strip():
        raise ValueError(
            "MAIL_SMTP_ADDR is set but MAIL_FROM is empty. Name the sender mail "
            "goes out as, such as Unicon <no-reply@contests.example.org>."
        )
    port = values.get("MAIL_SMTP_PORT", "587").strip()
    if not port.isdigit() or not 0 < int(port) < 65536:
        raise ValueError(f"MAIL_SMTP_PORT is {port!r}, which is not a port number.")


def refuse_bad_stream_caps(values: dict[str, str]) -> None:
    """Stop when a cap on live streams is not a number nginx takes. The proxy
    refuses to start on one, and with it sign-in and every page; empty is
    the default compose fills in.
    """
    for key in ("UNICON_LIVE_STREAMS", "UNICON_LIVE_STREAMS_PER_ADDRESS"):
        given = values.get(key, "")
        if given and not (given.isdigit() and 1 <= int(given) <= LIVE_STREAMS_CEILING):
            raise ValueError(
                f"{key} is {given!r}. It is how many live streams the proxy "
                f"holds, a whole number from 1 to {LIVE_STREAMS_CEILING}, or empty "
                "for the default."
            )


def _generate_missing_secrets(values: dict[str, str], summary: Summary) -> None:
    for key, generate in GENERATORS.items():
        if values.get(key):
            summary.record(f"secret {key}", created=False)
            continue
        values[key] = generate()
        summary.record(f"secret {key}", created=True)


def _start_storage(compose: Compose, values: dict[str, str], summary: Summary) -> None:
    print("starting postgres and garage")
    compose.up("postgres", "garage")
    wait_for("postgres", lambda: compose.is_healthy("postgres"))
    postgres.sync_role_passwords(
        compose,
        "postgres",
        {
            "forgejo": values["FORGEJO_DB_PASSWORD"],
            "unicon": values["UNICON_DB_PASSWORD"],
        },
    )

    garage = Garage(compose, "garage")
    wait_for("garage", garage.is_answering)
    summary.record("garage cluster layout", garage.ensure_layout())

    bucket_ids: dict[str, str] = {}
    for name in (FORGEJO_LFS_BUCKET, *UNICON_BUCKETS):
        bucket_id, created = garage.ensure_bucket(name)
        bucket_ids[name] = bucket_id
        summary.record(f"garage bucket {name}", created)

    garage.expire_uploads(bucket_ids[UPLOADS_BUCKET])

    forgejo_key, created = garage.ensure_key("forgejo-lfs")
    summary.record("garage key forgejo-lfs", created)
    garage.allow_read_write(bucket_ids[FORGEJO_LFS_BUCKET], forgejo_key.access_key_id)
    values["FORGEJO_S3_ACCESS_KEY"] = forgejo_key.access_key_id
    values["FORGEJO_S3_SECRET_KEY"] = forgejo_key.secret_access_key

    backend_key, created = garage.ensure_key("unicon-backend")
    summary.record("garage key unicon-backend", created)
    for name in UNICON_BUCKETS:
        garage.allow_read_write(bucket_ids[name], backend_key.access_key_id)
    values["UNICON_S3_ACCESS_KEY"] = backend_key.access_key_id
    values["UNICON_S3_SECRET_KEY"] = backend_key.secret_access_key


def _start_forgejo(compose: Compose, values: dict[str, str], summary: Summary) -> None:
    print("starting forgejo")
    compose.up("forgejo")
    wait_for("forgejo", lambda: compose.is_healthy("forgejo"), timeout_seconds=300.0)

    forgejo = Forgejo(compose, "forgejo")
    summary.record(
        f"forgejo account {BACKEND_ACCOUNT}",
        forgejo.ensure_user(
            BACKEND_ACCOUNT,
            values["FORGEJO_BACKEND_PASSWORD"],
            f"{BACKEND_ACCOUNT}@unicon.invalid",
            admin=True,
        ),
    )

    if forgejo.token_is_valid(values.get("UNICON_FORGE_ADMIN_TOKEN", "")):
        summary.record("forgejo admin token", created=False)
    else:
        values["UNICON_FORGE_ADMIN_TOKEN"] = forgejo.mint_access_token(
            BACKEND_ACCOUNT, values["FORGEJO_BACKEND_PASSWORD"]
        )
        summary.record("forgejo admin token", created=True)

    unicon_app, created = forgejo.ensure_oauth_application(
        BACKEND_ACCOUNT,
        values["FORGEJO_BACKEND_PASSWORD"],
        name="Unicon",
        redirect_uri=f"{values['UNICON_PUBLIC_URL']}/api/v1/auth/callback",
        known=_known_application(
            values.get("UNICON_FORGE_OAUTH_CLIENT_ID"),
            values.get("UNICON_FORGE_OAUTH_CLIENT_SECRET"),
        ),
    )
    values["UNICON_FORGE_OAUTH_CLIENT_ID"] = unicon_app.client_id
    values["UNICON_FORGE_OAUTH_CLIENT_SECRET"] = unicon_app.client_secret
    summary.record("forgejo oauth application Unicon", created)


def _copy_actions(compose: Compose, values: dict[str, str], summary: Summary) -> None:
    print("copying the actions")
    forgejo = Forgejo(compose, "forgejo")
    token = values["UNICON_FORGE_ADMIN_TOKEN"]
    repos = PlatformRepos(forgejo, token)
    for copy, moved in actions.copy_actions(forgejo, repos, (BACKEND_ACCOUNT, token)):
        summary.record(f"action copy {copy} at its pin", moved)


def _seed_platform(compose: Compose, values: dict[str, str], summary: Summary) -> None:
    """The platform org and its package store."""
    repos = PlatformRepos(
        Forgejo(compose, "forgejo"), values["UNICON_FORGE_ADMIN_TOKEN"]
    )
    summary.record(f"forgejo organisation {PLATFORM_ORG}", repos.ensure_platform_org())
    summary.record(
        "package store unicon/packages",
        repos.ensure_repository(PLATFORM_ORG, "packages"),
    )


def _register_dev_runners(
    compose: Compose, values: dict[str, str], summary: Summary
) -> None:
    """The development stack's two runners, each registered at Forgejo once
    and again when Forgejo no longer knows the one in .env."""
    forgejo = Forgejo(compose, "forgejo")
    token = values["UNICON_FORGE_ADMIN_TOKEN"]
    known = runners.registered(forgejo, token)
    for name in runners.DEV_RUNNERS:
        key = f"DEV_RUNNER_{name.upper()}"
        if values.get(f"{key}_UUID") in known:
            summary.record(f"runner {name}", created=False)
            continue
        values[f"{key}_UUID"], values[f"{key}_TOKEN"] = runners.register(
            forgejo, token, f"dev-{name}"
        )
        summary.record(f"runner {name}", created=True)


def recreate_changed(
    compose: Compose, *services: str, force: Collection[str] = ()
) -> None:
    """Bring each running service up to the values now in .env.

    A running container keeps the environment it started with, so a re-minted
    token would sit in .env while the backend kept presenting the revoked one.
    `up` recreates a container when the configuration compose works out from
    the compose files and .env, interpolated values included, differs from
    the one the container was made with, and leaves it alone otherwise; so
    every running service gets an `up` and compose decides. A service that is
    not running is left as it is, since the app and the dev overlay's
    runners run only when someone started the `app` profile; whatever starts
    them with `up` gives them the new values.

    Compose leaves a config's interpolated `content` out of what it compares,
    so a runner whose labels changed looks unchanged to it: each service in
    `force` is recreated whether compose sees a change or not.
    """
    for service in services:
        if not compose.is_running(service):
            continue
        before = compose.container_id(service)
        compose.up(service, force_recreate=service in force)
        if compose.container_id(service) != before:
            print(f"recreated {service}, as its configuration changed")


def _known_application(
    client_id: str | None, client_secret: str | None
) -> OAuthApplication | None:
    if client_id and client_secret:
        return OAuthApplication(client_id, client_secret)
    return None
