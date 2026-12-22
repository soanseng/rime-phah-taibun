// 寫台文重排模型: scripts/train_rank_lm.py export 出的字元 Transformer。
// 權重 int8 (逐列 scale), 無任何外部依賴; 算法佮 PyTorch 版
// (nn.TransformerEncoderLayer, norm_first, gelu, 權重佮 embedding 共用) 仝款。
#ifndef PHAH_RANK_RANK_MODEL_H_
#define PHAH_RANK_RANK_MODEL_H_

#include <cstdint>
#include <memory>
#include <string>
#include <unordered_map>
#include <vector>

namespace phah_rank {

struct Matrix {
  int rows = 0;
  int cols = 0;
  std::vector<float> scale;  // 逐列
  std::vector<int8_t> data;  // rows x cols
};

struct Layer {
  std::vector<float> ln1_w, ln1_b, qkv_b, out_b, ln2_w, ln2_b, fc1_b, fc2_b;
  Matrix qkv, out, fc1, fc2;
};

class Model {
 public:
  static std::unique_ptr<Model> Load(const std::string& path, std::string* error);

  // 逐个 text: log P(text | context) (逐字加總)。仝樣的頭一段 (前文、候選開頭)
  // 干焦算一擺。超過 budget (毫秒, 0 = 無限) 就停, 回傳的比 texts 少。
  std::vector<float> Score(const std::string& context,
                           const std::vector<std::string>& texts,
                           int budget_ms = 0);

 private:
  Model() = default;
  std::vector<int> Encode(const std::string& utf8) const;
  void Step(int token, int position);
  const std::vector<float>& LogProbs(int position);

  int vocab_ = 0, dim_ = 0, heads_ = 0, context_ = 0;
  std::unordered_map<uint32_t, int> ids_;
  Matrix embedding_;
  std::vector<float> position_, norm_w_, norm_b_;
  std::vector<Layer> layers_;

  // KV cache 佮逐位置的最後隱藏層、log P (逐个位置干焦算一擺)
  std::vector<int> cached_;
  std::vector<std::vector<float>> keys_, values_;
  std::vector<float> hidden_;
  std::vector<std::vector<float>> logp_;
  std::vector<bool> logp_ready_;
  // Step 的工作區
  std::vector<float> x_, h_, qkv_, attn_, mix_, ff_, tmp_;
  std::vector<int8_t> quant_;
};

}  // namespace phah_rank

#endif  // PHAH_RANK_RANK_MODEL_H_
