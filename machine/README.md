# Grading machine setup

[setup.py](setup.py) makes an Ubuntu 24.04 machine or VM one grading
machine: one Forgejo runner that takes one job at a time. Unicon serves it
at `/machines/setup.py`, and "Add machine" on the Machines page shows the
line to run as root:

```sh
curl -fsSLo setup.py <unicon>/machines/setup.py && sudo python3 setup.py setup --server <forgejo> --uuid <uuid> --owner <owner>
```

It asks for the runner's token, which the same page shows. It needs
docker-ce, docker-ce-rootless-extras, uidmap, nftables and systemd. A
machine with NVIDIA GPUs also needs NVIDIA's driver and its container
toolkit, nvidia-container-toolkit 1.18 or newer.

## What it changes

- Two users: `unicon-grader`, whose rootless Docker runs every job, and
  `unicon-runner`, a system user that runs the runner.
- The root Docker daemon is stopped and disabled.
- A network wall (`inet unicon-wall` in nftables): `unicon-grader` reaches
  Forgejo's address and port only. Every other user is untouched.
- Forgejo's name is pinned in `/etc/hosts`, and containers get no DNS.
- The cgroup2 hierarchy is remounted with `memory_localevents`, and
  `unicon-grader`'s slice is capped at the machine's memory less 1 GB.
- On a kernel that restricts user namespaces, an AppArmor profile lets
  rootlesskit make one.
- The runner binary, copied from its pinned image and checked by SHA-256,
  at `/usr/local/bin/forgejo-runner`, its config at
  `/var/lib/unicon-runner/config.yml`.
- Units: `unicon-wall`, `unicon-cgroup`, `unicon-runner` and
  `unicon-prune`, with its timer, in `/etc/systemd/system`, and
  `unicon-docker` as a user unit of `unicon-grader`.
- With NVIDIA's driver loaded: the toolkit's `nvidia-cdi-refresh` service
  writes its CDI spec to `/etc/cdi/nvidia.yaml`
  (`/etc/nvidia-container-toolkit/nvidia-cdi-refresh.env`), which the
  daemon reads, and every job gets every GPU (`--device
  nvidia.com/gpu=all`).

The runner's labels say what the machine has: memory less 1 GB, online
CPUs, disk under Docker's data root, and its GPUs, the smallest one's
memory and the newest CUDA its driver runs, measured in a container
given the GPUs as a job is; a GPU's memory at most 64 MB short of a whole
GB counts as that GB, since a card reports a little under its size (4095
MB for 4 GB). The disk label leaves 10 GB for the system
and a quarter of the filesystem for the package cache, which is capped
there. Each container's log is capped at 20 MB.

Each job names the exec image it runs in, which the machine pulls from
Forgejo, through the wall, with the job's own token, so a new exec release
reaches the machine with its next job. At setup and once a day after,
`unicon-prune` removes every image but the two newest and the
self-test's, `python:3.14-slim`, exec's own base, which setup pulls.

## What it checks

Setup runs the self-test last, and `sudo python3 setup.py self-test`
runs it any time. It checks that the wall is loaded and holds, that the
daemon is rootless on cgroup v2, that memory and process limits bite, that
a box's memory kill does not mark its job killed, that a privileged
container opens no block device, that root Docker is stopped, the kernel's
settings, the slice's cap, and, with NVIDIA's driver loaded, that a job
sees the GPUs. The runner starts only when every check
passes.

## Running it again

Run the same line again, for example after a change to the machine. It stops the runner first, keeps the token, measures
again, and starts the runner once the self-test passes.

## Removing it

Delete the machine on the Machines page first. Then, as root:

```sh
uid=$(id -u unicon-grader)
systemctl disable --now unicon-runner.service unicon-prune.timer unicon-wall.service unicon-cgroup.service
runuser -u unicon-grader -- env XDG_RUNTIME_DIR=/run/user/$uid systemctl --user disable --now unicon-docker.service
loginctl disable-linger unicon-grader
userdel -r unicon-grader && userdel unicon-runner
rm -rf /etc/unicon /var/lib/unicon-runner /usr/local/bin/forgejo-runner \
  /etc/systemd/system/unicon-*.service /etc/systemd/system/unicon-prune.timer \
  /etc/systemd/system/user-$uid.slice.d \
  /etc/systemd/system/user@.service.d/delegate.conf \
  /etc/tmpfiles.d/unicon-docker.conf /etc/apparmor.d/unicon-rootlesskit \
  /etc/nvidia-container-toolkit/nvidia-cdi-refresh.env /etc/cdi/nvidia.yaml
systemctl daemon-reload
```

Then delete the lines from `# unicon machine names: begin` to `end` in
`/etc/hosts`, and turn root Docker back on if you want it. The cgroup
option lasts until the next reboot.
