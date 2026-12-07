# judgekit/detect@v1

Runs a Python or C++ solution on one test without the entrant naming its
language: a detect script reads the code first, and a file with
`#include` in it is C++, anything else Python. Then `judgekit/compare@v1`
compares what the solution printed with the answer file, word by word.

Only Python and C++ are made ready for a task on it, as the detect
script's `language` can be only one of the two.
