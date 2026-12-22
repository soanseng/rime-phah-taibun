// 驗證用: 讀 stdin 逐列「前文\t候選1\t候選2…」, 印仝款次序的 log P (空格隔開)。
//   g++ -O3 -ffast-math -std=c++17 -Isrc tools/score.cc src/rank_model.cc -o score
#include <iostream>
#include <sstream>

#include "rank_model.h"

int main(int argc, char* argv[]) {
  if (argc != 2) {
    std::cerr << "usage: score MODEL < rows.tsv\n";
    return 2;
  }
  std::string error;
  auto model = phah_rank::Model::Load(argv[1], &error);
  if (!model) {
    std::cerr << error << '\n';
    return 1;
  }
  std::string line;
  while (std::getline(std::cin, line)) {
    std::stringstream fields(line);
    std::string context, text;
    std::getline(fields, context, '\t');
    std::vector<std::string> texts;
    while (std::getline(fields, text, '\t')) texts.push_back(text);
    const auto scores = model->Score(context, texts);
    for (size_t i = 0; i < scores.size(); ++i) std::cout << (i ? " " : "") << scores[i];
    std::cout << '\n';
  }
  return 0;
}
