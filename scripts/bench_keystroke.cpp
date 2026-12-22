// 每鍵延遲量測: 逐鍵送進 librime, 分開記 process_key 佮 get_context 的時間。
// usage: bench_keystroke LUA_PLUGIN SHARED_DATA USER_DATA SCHEMA_ID SENTENCES_TXT REPS
// 輸出 TSV: schema <TAB> phase <TAB> n <TAB> mean_ms <TAB> p50 <TAB> p95 <TAB> p99 <TAB> max
#include <rime_api.h>

#include <algorithm>
#include <chrono>
#include <cstdlib>
#include <dlfcn.h>
#include <fstream>
#include <iostream>
#include <string>
#include <vector>

using Clock = std::chrono::steady_clock;

static double ms_since(Clock::time_point t0) {
  return std::chrono::duration<double, std::milli>(Clock::now() - t0).count();
}

static void report(const std::string& schema, const char* phase, std::vector<double>& v) {
  if (v.empty()) return;
  std::sort(v.begin(), v.end());
  double sum = 0;
  for (double x : v) sum += x;
  auto pct = [&](double p) { return v[std::min(v.size() - 1, size_t(p * v.size()))]; };
  std::cout << schema << '\t' << phase << '\t' << v.size() << '\t' << sum / v.size() << '\t' << pct(0.5) << '\t'
            << pct(0.95) << '\t' << pct(0.99) << '\t' << v.back() << '\n';
}

int main(int argc, char* argv[]) {
  if (argc != 7) {
    std::cerr << "usage: bench_keystroke LUA_PLUGIN SHARED_DATA USER_DATA SCHEMA_ID SENTENCES_TXT REPS\n";
    return 2;
  }
  void* lua = dlopen(argv[1], RTLD_NOW | RTLD_GLOBAL);
  if (!lua) {
    std::cerr << "cannot load librime-lua: " << dlerror() << '\n';
    return 2;
  }
  void* octagram = nullptr;
  if (const char* path = getenv("RIME_OCTAGRAM_PLUGIN")) {
    octagram = dlopen(path, RTLD_NOW | RTLD_GLOBAL);
    if (!octagram) {
      std::cerr << "cannot load librime-octagram: " << dlerror() << '\n';
      return 2;
    }
  }
  const std::string schema = argv[4];
  const int reps = std::atoi(argv[6]);
  std::vector<std::string> sentences;
  {
    std::ifstream in(argv[5]);
    std::string line;
    while (std::getline(in, line))
      if (!line.empty() && line[0] != '#') sentences.push_back(line);
  }

  RimeApi* api = rime_get_api();
  const char* rank_path = getenv("RIME_PHAH_RANK_PLUGIN");  // 重排外掛 (量延遲)
  if (rank_path && !dlopen(rank_path, RTLD_NOW | RTLD_GLOBAL)) {
    std::cerr << "cannot load librime-phah-rank: " << dlerror() << '\n';
    return 2;
  }
  std::vector<const char*> modules{"default", "lua"};
  if (octagram) modules.push_back("octagram");
  if (rank_path) modules.push_back("phah_rank");
  modules.push_back(nullptr);
  RIME_STRUCT(RimeTraits, traits);
  const std::string build_dir = std::string(argv[3]) + "/build";
  traits.shared_data_dir = argv[2];
  traits.user_data_dir = argv[3];
  traits.prebuilt_data_dir = build_dir.c_str();
  traits.staging_dir = build_dir.c_str();
  traits.distribution_name = "Phah Tai-bun Bench";
  traits.distribution_code_name = "phah_taibun_bench";
  traits.distribution_version = "1";
  traits.app_name = "phah_taibun.bench";
  traits.modules = modules.data();
  traits.log_dir = "";
  traits.min_log_level = 3;
  api->setup(&traits);
  api->initialize(&traits);
  const RimeSessionId session = api->create_session();
  if (!session || !api->select_schema(session, schema.c_str())) {
    std::cerr << "cannot create session for " << schema << '\n';
    api->finalize();
    return 1;
  }

  // BENCH_DUMP=path: 每鍵頭一頁候選 (text<TAB>comment) 寫入, 予前後兩版逐字比對
  std::ofstream dump;
  if (const char* path = getenv("BENCH_DUMP")) dump.open(path);
  std::vector<double> process, context, total, first;
  size_t cands_seen = 0;
  for (int rep = -2; rep < reps; ++rep) {  // 前兩輪暖機 (載入字典頁、Lua 模組) 毋記
    for (const std::string& s : sentences) {
      for (size_t i = 0; i < s.size(); ++i) {
        const std::string key(1, s[i]);
        auto t0 = Clock::now();
        api->simulate_key_sequence(session, key.c_str());
        const double p = ms_since(t0);
        auto t1 = Clock::now();
        RIME_STRUCT(RimeContext, ctx);
        if (api->get_context(session, &ctx)) {
          cands_seen += ctx.menu.num_candidates;
          if (dump && rep == 0) {
            dump << s.substr(0, i + 1) << '\t';
            for (int k = 0; k < ctx.menu.num_candidates; ++k)
              dump << ctx.menu.candidates[k].text << '|' << (ctx.menu.candidates[k].comment ? ctx.menu.candidates[k].comment : "") << ';';
            dump << '\n';
          }
          api->free_context(&ctx);
        }
        const double c = ms_since(t1);
        if (rep >= 0) {
          process.push_back(p);
          context.push_back(c);
          total.push_back(p + c);
          if (i == 0) first.push_back(p + c);
        }
      }
      api->simulate_key_sequence(session, "{Escape}");
    }
  }
  report(schema, "process_key", process);
  report(schema, "get_context", context);
  report(schema, "total", total);
  report(schema, "first_key", first);
  std::cerr << "candidates seen: " << cands_seen << '\n';
  api->destroy_session(session);
  api->finalize();
  dlclose(lua);
  return 0;
}
