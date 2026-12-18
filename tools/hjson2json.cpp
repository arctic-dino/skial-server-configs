// Parse an HJSON file with async2's parser (the servers' own) and print it as JSON.
// If it does not parse: print "LINE:COLUMN: message" to stderr and exit 1.
#include <cstdio>
#include <fstream>
#include <sstream>
#include "hjson_parse.h"
#include "data_node.h"

int main(int argc, char** argv) {
    if (argc != 2) { fprintf(stderr, "usage: hjson2json FILE\n"); return 2; }
    std::ifstream f(argv[1], std::ios::binary);
    if (!f) { fprintf(stderr, "%s: cannot open\n", argv[1]); return 2; }
    std::stringstream ss; ss << f.rdbuf();
    std::string text = ss.str();
    HjsonError err;
    DataNode* root = HjsonParse(text.data(), text.size(), &err);
    if (!root) { fprintf(stderr, "%d:%d: %s\n", err.line, err.column, err.message.c_str()); return 1; }
    std::string json = DataSerializeJson(*root, false);
    fwrite(json.data(), 1, json.size(), stdout);
    putchar('\n');
    return 0;
}
