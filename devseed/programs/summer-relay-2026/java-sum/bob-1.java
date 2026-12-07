import java.io.IOException;
import java.nio.file.Path;
import java.util.Scanner;

class Main {
    public static void main(String[] args) throws IOException {
        Scanner input = new Scanner(Path.of("/data/input"));
        System.out.println(input.nextLong() + input.nextLong());
    }
}
