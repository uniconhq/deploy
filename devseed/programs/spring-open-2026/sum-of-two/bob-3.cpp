#include <fstream>
#include <iostream>
int main() { std::ifstream in("/data/input"); long long a, b; in >> a >> b; std::cout << a+b << '\n'; }
