#include "rank_model.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstring>
#include <fstream>

namespace phah_rank {
namespace {

constexpr char kMagic[8] = {'P', 'H', 'R', 'K', '1', '\n', 0, 0};
constexpr int kUnknown = 0;
constexpr int kBos = 1;

class Reader {
 public:
  explicit Reader(std::istream& in) : in_(in) {}
  template <class T>
  bool Read(T* data, size_t count) {
    in_.read(reinterpret_cast<char*>(data), static_cast<std::streamsize>(count * sizeof(T)));
    return static_cast<bool>(in_);
  }
  bool Floats(std::vector<float>* v, size_t n) {
    v->resize(n);
    return Read(v->data(), n);
  }
  bool Quantized(Matrix* m, int rows, int cols) {
    m->rows = rows;
    m->cols = cols;
    if (!Floats(&m->scale, rows)) return false;
    m->data.resize(static_cast<size_t>(rows) * cols);
    return Read(m->data.data(), m->data.size());
  }

 private:
  std::istream& in_;
};

// x 量化做 int8, 回傳伊的 scale
float Quantize(const float* x, int n, int8_t* out) {
  float peak = 0;
  for (int i = 0; i < n; ++i) peak = std::max(peak, std::fabs(x[i]));
  const float scale = peak > 0 ? peak / 127.0f : 1.0f;
  const float inverse = 1.0f / scale;
  for (int i = 0; i < n; ++i) out[i] = static_cast<int8_t>(std::lrintf(x[i] * inverse));
  return scale;
}

// out = m @ x (+ bias)
void MatVec(const Matrix& m, const float* x, const float* bias, std::vector<int8_t>& quant, float* out) {
  const int cols = m.cols;
  const float x_scale = Quantize(x, cols, quant.data());
  const int8_t* q = quant.data();
  for (int r = 0; r < m.rows; ++r) {
    const int8_t* w = m.data.data() + static_cast<size_t>(r) * cols;
    int32_t acc = 0;
    for (int c = 0; c < cols; ++c) acc += static_cast<int32_t>(w[c]) * q[c];
    out[r] = static_cast<float>(acc) * x_scale * m.scale[r] + (bias ? bias[r] : 0.0f);
  }
}

void LayerNorm(const float* x, const std::vector<float>& w, const std::vector<float>& b, float* out) {
  const int n = static_cast<int>(w.size());
  float mean = 0;
  for (int i = 0; i < n; ++i) mean += x[i];
  mean /= n;
  float var = 0;
  for (int i = 0; i < n; ++i) var += (x[i] - mean) * (x[i] - mean);
  const float inverse = 1.0f / std::sqrt(var / n + 1e-5f);
  for (int i = 0; i < n; ++i) out[i] = (x[i] - mean) * inverse * w[i] + b[i];
}

float Dot(const float* a, const float* b, int n) {
  float sum = 0;
  for (int i = 0; i < n; ++i) sum += a[i] * b[i];
  return sum;
}

// UTF-8 → code points; 壞的位元組當做 U+FFFD
std::vector<uint32_t> Decode(const std::string& s) {
  std::vector<uint32_t> out;
  size_t i = 0;
  while (i < s.size()) {
    const auto c = static_cast<unsigned char>(s[i]);
    const int extra = c < 0x80 ? 0 : (c >> 5) == 6 ? 1 : (c >> 4) == 14 ? 2 : (c >> 3) == 30 ? 3 : -1;
    if (extra < 0 || i + extra >= s.size()) {
      out.push_back(0xFFFD);
      ++i;
      continue;
    }
    uint32_t point = extra == 0 ? c : c & (0x3F >> extra);
    for (int k = 1; k <= extra; ++k) point = (point << 6) | (static_cast<unsigned char>(s[i + k]) & 0x3F);
    out.push_back(point);
    i += extra + 1;
  }
  return out;
}

}  // namespace

std::unique_ptr<Model> Model::Load(const std::string& path, std::string* error) {
  std::ifstream file(path, std::ios::binary);
  if (!file) {
    *error = "cannot open " + path;
    return nullptr;
  }
  Reader in(file);
  char magic[8];
  uint32_t header[6];  // vocab, dim, layers, heads, context, chars
  if (!in.Read(magic, 8) || std::memcmp(magic, kMagic, 8) != 0 || !in.Read(header, 6)) {
    *error = path + " is not a PHRK1 model";
    return nullptr;
  }
  std::unique_ptr<Model> model(new Model());
  model->vocab_ = header[0];
  model->dim_ = header[1];
  model->heads_ = header[3];
  model->context_ = header[4];
  const int dim = model->dim_;
  if (header[0] < 2 || header[0] > 100000 || dim < 1 || dim > 4096 || header[2] > 64 || model->heads_ < 1 ||
      dim % model->heads_ != 0 || model->context_ < 2 || model->context_ > 4096 || header[5] >= header[0]) {
    *error = path + ": bad header";
    return nullptr;
  }
  for (uint32_t i = 0; i < header[5]; ++i) {
    uint32_t pair[2];
    if (!in.Read(pair, 2) || pair[1] >= header[0]) {
      *error = path + ": bad vocabulary";
      return nullptr;
    }
    model->ids_[pair[0]] = static_cast<int>(pair[1]);
  }
  bool ok = in.Quantized(&model->embedding_, model->vocab_, dim) &&
            in.Floats(&model->position_, static_cast<size_t>(model->context_) * dim);
  model->layers_.resize(header[2]);
  for (Layer& l : model->layers_) {
    ok = ok && in.Floats(&l.ln1_w, dim) && in.Floats(&l.ln1_b, dim) && in.Quantized(&l.qkv, 3 * dim, dim) &&
         in.Floats(&l.qkv_b, 3 * dim) && in.Quantized(&l.out, dim, dim) && in.Floats(&l.out_b, dim) &&
         in.Floats(&l.ln2_w, dim) && in.Floats(&l.ln2_b, dim) && in.Quantized(&l.fc1, 4 * dim, dim) &&
         in.Floats(&l.fc1_b, 4 * dim) && in.Quantized(&l.fc2, dim, 4 * dim) && in.Floats(&l.fc2_b, dim);
  }
  ok = ok && in.Floats(&model->norm_w_, dim) && in.Floats(&model->norm_b_, dim);
  if (!ok || file.peek() != std::char_traits<char>::eof()) {
    *error = path + ": truncated or oversized";
    return nullptr;
  }

  const size_t cache = static_cast<size_t>(model->context_) * dim;
  model->keys_.assign(header[2], std::vector<float>(cache));
  model->values_.assign(header[2], std::vector<float>(cache));
  model->hidden_.resize(cache);
  model->logp_.resize(model->context_);
  model->logp_ready_.assign(model->context_, false);
  model->x_.resize(dim);
  model->h_.resize(dim);
  model->qkv_.resize(3 * dim);
  model->attn_.resize(model->context_);
  model->mix_.resize(dim);
  model->ff_.resize(4 * dim);
  model->tmp_.resize(dim);
  model->quant_.resize(4 * dim);
  return model;
}

std::vector<int> Model::Encode(const std::string& utf8) const {
  std::vector<int> out;
  for (uint32_t point : Decode(utf8)) {
    auto it = ids_.find(point);
    out.push_back(it == ids_.end() ? kUnknown : it->second);
  }
  return out;
}

void Model::Step(int token, int position) {
  const int dim = dim_;
  const int head = dim / heads_;
  const int8_t* row = embedding_.data.data() + static_cast<size_t>(token) * dim;
  const float* pos = position_.data() + static_cast<size_t>(position) * dim;
  for (int i = 0; i < dim; ++i) x_[i] = row[i] * embedding_.scale[token] + pos[i];

  for (size_t n = 0; n < layers_.size(); ++n) {
    const Layer& l = layers_[n];
    LayerNorm(x_.data(), l.ln1_w, l.ln1_b, h_.data());
    MatVec(l.qkv, h_.data(), l.qkv_b.data(), quant_, qkv_.data());
    float* keys = keys_[n].data();
    float* values = values_[n].data();
    std::copy_n(qkv_.data() + dim, dim, keys + static_cast<size_t>(position) * dim);
    std::copy_n(qkv_.data() + 2 * dim, dim, values + static_cast<size_t>(position) * dim);
    const float scale = 1.0f / std::sqrt(static_cast<float>(head));
    for (int h = 0; h < heads_; ++h) {
      const float* query = qkv_.data() + h * head;
      float peak = -1e30f;
      for (int j = 0; j <= position; ++j) {
        attn_[j] = Dot(query, keys + static_cast<size_t>(j) * dim + h * head, head) * scale;
        peak = std::max(peak, attn_[j]);
      }
      float total = 0;
      for (int j = 0; j <= position; ++j) total += attn_[j] = std::exp(attn_[j] - peak);
      float* mix = mix_.data() + h * head;
      std::fill_n(mix, head, 0.0f);
      for (int j = 0; j <= position; ++j) {
        const float weight = attn_[j] / total;
        const float* value = values + static_cast<size_t>(j) * dim + h * head;
        for (int i = 0; i < head; ++i) mix[i] += weight * value[i];
      }
    }
    MatVec(l.out, mix_.data(), l.out_b.data(), quant_, tmp_.data());
    for (int i = 0; i < dim; ++i) x_[i] += tmp_[i];

    LayerNorm(x_.data(), l.ln2_w, l.ln2_b, h_.data());
    MatVec(l.fc1, h_.data(), l.fc1_b.data(), quant_, ff_.data());
    for (float& v : ff_) v *= 0.5f * (1.0f + std::erf(v * 0.70710678118654752f));  // gelu
    MatVec(l.fc2, ff_.data(), l.fc2_b.data(), quant_, tmp_.data());
    for (int i = 0; i < dim; ++i) x_[i] += tmp_[i];
  }
  LayerNorm(x_.data(), norm_w_, norm_b_, hidden_.data() + static_cast<size_t>(position) * dim);
  logp_ready_[position] = false;
}

const std::vector<float>& Model::LogProbs(int position) {
  std::vector<float>& out = logp_[position];
  if (logp_ready_[position]) return out;
  out.resize(vocab_);
  MatVec(embedding_, hidden_.data() + static_cast<size_t>(position) * dim_, nullptr, quant_, out.data());
  const float peak = *std::max_element(out.begin(), out.end());
  float total = 0;
  for (float v : out) total += std::exp(v - peak);
  const float shift = peak + std::log(total);
  for (float& v : out) v -= shift;
  logp_ready_[position] = true;
  return out;
}

std::vector<float> Model::Score(const std::string& context, const std::vector<std::string>& texts, int budget_ms) {
  const auto deadline = std::chrono::steady_clock::now() + std::chrono::milliseconds(budget_ms);
  std::vector<int> prefix{kBos};
  const std::vector<int> before = Encode(context);
  prefix.insert(prefix.end(), before.begin(), before.end());

  std::vector<float> scores;
  scores.reserve(texts.size());
  for (const std::string& text : texts) {
    if (budget_ms > 0 && std::chrono::steady_clock::now() > deadline) break;
    const std::vector<int> target = Encode(text);
    std::vector<int> ids = prefix;
    ids.insert(ids.end(), target.begin(), target.end());
    const int excess = static_cast<int>(ids.size()) - context_;
    if (excess > 0) {  // 前文傷長就對頭切, BOS 留咧
      ids.erase(ids.begin() + 1, ids.begin() + 1 + excess);
    }
    const int length = static_cast<int>(ids.size());
    const int scored = std::min<int>(static_cast<int>(target.size()), length - 1);
    // 仝頭一段沿用 cache; 上尾彼个字 (ids[length-1]) 毋免算伊的輸出
    int reuse = 0;
    while (reuse < length - 1 && reuse < static_cast<int>(cached_.size()) && cached_[reuse] == ids[reuse]) ++reuse;
    cached_.resize(reuse);
    for (int p = reuse; p < length - 1; ++p) {
      Step(ids[p], p);
      cached_.push_back(ids[p]);
    }
    float sum = 0;
    for (int p = length - 1 - scored; p < length - 1; ++p) sum += LogProbs(p)[ids[p + 1]];
    scores.push_back(sum);
  }
  return scores;
}

}  // namespace phah_rank
