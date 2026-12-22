// 候選排序評測的重放器 (scripts/ranking_bench.py 用)。
// ITEMS_TSV 逐列: id<TAB>context<TAB>keys。候選由測試專用的 lua filter
// bench_dump 寫入 BENCH_OUT; 遮掉「上屏」, 逐列獨立, 所以會使分片平行。
#include <dlfcn.h>

#include <cstdlib>
#include <fstream>
#include <iostream>
#include <string>

#include "rime_api.h"

namespace {
constexpr int kMaxPull = 60;
}

int main(int argc, char* argv[]) {
  if (argc != 5) {
    std::cerr << "usage: ranking_bench LUA_PLUGIN SHARED_DATA USER_DATA ITEMS_TSV\n";
    return 2;
  }
  const char* octagram_path = getenv("RIME_OCTAGRAM_PLUGIN");
  if (!dlopen(argv[1], RTLD_NOW | RTLD_GLOBAL) || !octagram_path || !dlopen(octagram_path, RTLD_NOW | RTLD_GLOBAL)) {
    std::cerr << "cannot load plugins: " << dlerror() << '\n';
    return 2;
  }
  // 重排外掛 (packaging/librime-phah-rank): 量伊的時才載入
  const char* rank_path = getenv("RIME_PHAH_RANK_PLUGIN");
  if (rank_path && !dlopen(rank_path, RTLD_NOW | RTLD_GLOBAL)) {
    std::cerr << "cannot load librime-phah-rank: " << dlerror() << '\n';
    return 2;
  }
  RimeApi* api = rime_get_api();
  const char* modules[] = {"default", "lua", "octagram", rank_path ? "phah_rank" : nullptr, nullptr};
  const std::string build_dir = std::string(argv[3]) + "/build";
  RIME_STRUCT(RimeTraits, traits);
  traits.shared_data_dir = argv[2];
  traits.user_data_dir = argv[3];
  traits.prebuilt_data_dir = build_dir.c_str();
  traits.staging_dir = build_dir.c_str();
  traits.distribution_name = "ranking bench";
  traits.distribution_code_name = "ranking_bench";
  traits.distribution_version = "1";
  traits.app_name = "phah_taibun.ranking_bench";
  traits.modules = modules;
  traits.log_dir = "";
  traits.min_log_level = 3;
  api->setup(&traits);
  api->initialize(&traits);
  const RimeSessionId session = api->create_session();
  if (!session || !api->select_schema(session, "phah_taibun")) {
    std::cerr << "cannot create a phah_taibun session\n";
    return 1;
  }
  // 量引擎組出來的漢字: 手動漢羅 (同 tests/rime_smoke.cpp run_corpus)
  api->set_option(session, "hanlo_manual", true);

  std::ifstream in(argv[4]);
  std::string line;
  while (std::getline(in, line)) {
    const auto a = line.find('\t');
    const auto b = line.find('\t', a + 1);
    if (a == std::string::npos || b == std::string::npos || b + 1 >= line.size()) {
      std::cerr << "bad row: " << line << '\n';
      return 2;
    }
    const std::string keys = line.substr(b + 1);
    api->set_property(session, "bench_context", line.substr(a + 1, b - a - 1).c_str());
    // 干焦尾鍵了後的候選才寫出去
    api->simulate_key_sequence(session, keys.substr(0, keys.size() - 1).c_str());
    api->set_property(session, "bench_id", line.substr(0, a).c_str());
    api->simulate_key_sequence(session, keys.substr(keys.size() - 1).c_str());
    RimeCandidateListIterator it = {0};
    if (api->candidate_list_begin(session, &it)) {
      for (int i = 0; i < kMaxPull && api->candidate_list_next(&it); ++i) {
      }
      api->candidate_list_end(&it);
    }
    api->set_property(session, "bench_id", "");
    api->clear_composition(session);
  }
  api->destroy_session(session);
  api->finalize();
  return 0;
}
