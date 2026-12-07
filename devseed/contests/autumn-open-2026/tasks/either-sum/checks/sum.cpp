#include <fstream>
#include <iostream>

int main() {
    std::ifstream input("/data/input");
    long long total = 0, n;
    while (input >> n) total += n;
    std::cout << total << "\n";
}
