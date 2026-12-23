// librime 外掛: phah_rank_filter。整句候選照「引擎權重 + w × 模型 log P」重排
// (規則佮 scripts/rerank_sim.py 的 rerank_real 仝款)。
//
// schema:
//   engine/filters: [phah_rank_filter, ...]   # 愛排佇改字的 filter 頭前
//   phah_rank: {model: phah_taibun.rank, weight: 0.4, top: 8, keep: 1, budget_ms: 100}
// 需要 translator/max_sentences > 1 (librime >= 1.17)。模型讀袂起就原樣放行。

#include <algorithm>
#include <deque>
#include <map>

#include <rime_api.h>  // RIME_DLL: 1.18 的標頭愛先有伊
#include <rime/common.h>
#include <rime/candidate.h>
#include <rime/component.h>
#include <rime/config.h>
#include <rime/context.h>
#include <rime/engine.h>
#include <rime/filter.h>
#include <rime/registry.h>
#include <rime/schema.h>
#include <rime/service.h>
#include <rime/translation.h>
#include <rime/gear/translator_commons.h>

#include "rank_model.h"

namespace phah_rank {

using rime::an;
using rime::As;
using rime::Candidate;
using rime::Phrase;

struct Settings {
  std::shared_ptr<Model> model;
  float weight = 0.4f;
  int top = 8;
  int keep = 1;  // 選單內底的整句數
  int budget_ms = 100;  // 超過就維持引擎次序 (0 = 無限)
};

// 逐个模型檔干焦讀一擺 (session 切換、部署了後攏沿用)
std::shared_ptr<Model> SharedModel(const std::string& name) {
  static std::map<std::string, std::shared_ptr<Model>> cache;
  auto found = cache.find(name);
  if (found != cache.end()) return found->second;
  auto& deployer = rime::Service::instance().deployer();
  std::shared_ptr<Model> model;
  std::string error;
  for (const auto& dir : {deployer.user_data_dir, deployer.shared_data_dir}) {
    if ((model = Model::Load((dir / name).string(), &error))) break;
  }
  if (!model) LOG(WARNING) << "phah_rank: " << error;
  cache[name] = model;
  return model;
}

// 全漢字、一字一音節的整句 (羅馬字抑是漢羅混寫的分數袂比得)
bool Comparable(const an<Phrase>& phrase) {
  const std::string& text = phrase->text();
  size_t points = 0;
  for (unsigned char c : text) {
    if (c < 0x80) return false;
    points += (c & 0xC0) != 0x80;
  }
  return points == phrase->code().size();
}

an<Phrase> FullSentence(const an<Candidate>& cand, size_t start, size_t end) {
  if (!cand || cand->type() != "sentence" || cand->start() != start || cand->end() != end) return nullptr;
  return As<Phrase>(Candidate::GetGenuineCandidate(cand));
}

// max_sentences 予引擎加出整句來揀; 選單干焦留 keep 句 (佮原本仝款一句), 詞候選照舊。
class RankedTranslation : public rime::Translation {
 public:
  RankedTranslation(an<rime::Translation> translation, const Settings& settings, const std::string& context)
      : inner_(std::move(translation)), settings_(settings) {
    Rerank(context);
    Settle();
  }

  an<Candidate> Peek() override {
    if (exhausted()) return nullptr;
    return ranked_.empty() ? inner_->Peek() : ranked_.front();
  }

  bool Next() override {
    if (exhausted()) return false;
    if (!ranked_.empty()) {
      ranked_.pop_front();
    } else {
      if (inner_->Peek()->type() == "sentence") ++sentences_;
      inner_->Next();
    }
    Settle();
    return !exhausted();
  }

 private:
  // 超過 keep 的整句跳過
  void Settle() {
    while (ranked_.empty() && !inner_->exhausted() && sentences_ >= settings_.keep &&
           inner_->Peek()->type() == "sentence") {
      inner_->Next();
    }
    set_exhausted(ranked_.empty() && inner_->exhausted());
  }

  // 頭名若是整句: 提頭前彼逝整句, 頭 top 个照新分數排, 留 keep 句
  void Rerank(const std::string& context) {
    if (inner_->exhausted()) return;
    const an<Candidate> head = inner_->Peek();
    const size_t start = head->start(), end = head->end();
    if (!FullSentence(head, start, end)) return;

    struct Entry {
      an<Candidate> cand;
      double score;
    };
    std::vector<Entry> run, pool;
    std::vector<std::string> texts;
    while (!inner_->exhausted() && static_cast<int>(run.size()) < settings_.top) {
      const an<Candidate> cand = inner_->Peek();
      const an<Phrase> phrase = FullSentence(cand, start, end);
      if (!phrase) break;
      run.push_back({cand, phrase->weight()});
      if (Comparable(phrase)) {
        pool.push_back(run.back());
        texts.push_back(phrase->text());
      }
      inner_->Next();
    }
    // 頭名是羅馬字/漢羅混寫 (分數袂比得) 抑是無模型: 照引擎次序
    if (settings_.model && !pool.empty() && pool.front().cand == run.front().cand) {
      const std::vector<float> scores = settings_.model->Score(context, texts, settings_.budget_ms);
      if (scores.size() == pool.size()) {  // 算袂赴 (超過 budget) 嘛照引擎次序
        for (size_t i = 0; i < pool.size(); ++i) pool[i].score += settings_.weight * scores[i];
        std::stable_sort(pool.begin(), pool.end(), [](const Entry& a, const Entry& b) { return a.score > b.score; });
        run = std::move(pool);
      } else {
        static bool logged = false;
        if (!logged) LOG(WARNING) << "phah_rank: over " << settings_.budget_ms << " ms budget, keeping engine order";
        logged = true;
      }
    }
    for (size_t i = 0; i < run.size() && static_cast<int>(i) < settings_.keep; ++i) ranked_.push_back(run[i].cand);
    sentences_ = static_cast<int>(ranked_.size());
  }

  an<rime::Translation> inner_;
  const Settings& settings_;
  std::deque<an<Candidate>> ranked_;
  int sentences_ = 0;
};

class PhahRankFilter : public rime::Filter {
 public:
  explicit PhahRankFilter(const rime::Ticket& ticket) : Filter(ticket) {
    if (!engine_ || !engine_->schema()) return;
    rime::Config* config = engine_->schema()->config();
    std::string model = "phah_taibun.rank";
    double weight = settings_.weight;
    config->GetString("phah_rank/model", &model);
    config->GetDouble("phah_rank/weight", &weight);
    config->GetInt("phah_rank/top", &settings_.top);
    config->GetInt("phah_rank/keep", &settings_.keep);
    config->GetInt("phah_rank/budget_ms", &settings_.budget_ms);
    settings_.weight = static_cast<float>(weight);
    settings_.model = SharedModel(model);
  }

  an<rime::Translation> Apply(an<rime::Translation> translation, rime::CandidateList* candidates) override {
    // 前文佮 script_translator 的 contextual_suggestions 仝款
    rime::Context* context = engine_->context();
    const auto& composition = context->composition();
    const size_t start = composition.empty() ? 0 : composition.back().start;
    const std::string before =
        start > 0 ? composition.GetTextBefore(start) : context->commit_history().latest_text();
    return rime::New<RankedTranslation>(translation, settings_, before);
  }

 private:
  Settings settings_;
};

}  // namespace phah_rank

// 安裝腳本另外編的 .so 用 librime 內部的 C++ 類別: 系統升級 librime 了後 ABI 可能無仝,
// 版本對袂著就莫登記 (引擎照原次序, 袂崩)。合入 librime 做伙編的 (APK、rime.dll) 免檢查。
#ifdef PHAH_RANK_LIBRIME
#define PHAH_RANK_STR(x) #x
#define PHAH_RANK_XSTR(x) PHAH_RANK_STR(x)
extern "C" __attribute__((used, visibility("default"))) const char phah_rank_built_for[] =
    "phah_rank for librime " PHAH_RANK_XSTR(PHAH_RANK_LIBRIME);
#endif

static void rime_phah_rank_initialize() {
#ifdef PHAH_RANK_LIBRIME
  const std::string built = PHAH_RANK_XSTR(PHAH_RANK_LIBRIME), running = rime_get_api()->get_version();
  if (built != running) {
    LOG(ERROR) << "phah_rank: built for librime " << built << " but running " << running << ", not enabled";
    return;
  }
#endif
  rime::Registry::instance().Register("phah_rank_filter", new rime::Component<phah_rank::PhahRankFilter>);
}

static void rime_phah_rank_finalize() {}

RIME_REGISTER_MODULE(phah_rank)
