// Function Sum's harness: reads two numbers from /data/input, calls the
// entrant's add and takes it when it returns their sum.
#include <fstream>

long long add(long long a, long long b);

int main() {
    std::ifstream input("/data/input");
    long long a, b;
    input >> a >> b;
    bool right = add(a, b) == a + b;
    std::ofstream("/box/out/verdict") << (right ? "accepted" : "wrong_answer") << "\n";
    std::ofstream("/box/out/score") << (right ? 1 : 0) << "\n";
}
