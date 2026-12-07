#include <fstream>
#include <iostream>

int main() {
    std::ifstream input("/data/input");
    long long a, b;
    input >> a >> b;
    std::cout << a + b << "\n";
}
