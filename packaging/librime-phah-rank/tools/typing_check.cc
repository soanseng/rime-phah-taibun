// 裝好了後真拍字: 部署使用者資料夾, 揀寫台文, 拍一串鍵, 印頭一頁候選 (UTF-8)。
// 用法: typing_check SHARED_DIR USER_DIR 鍵 [鍵…]     Windows 佮 Linux 共用 (干焦用 rime_api.h)
#include <cstdio>
#include <cstdlib>
#include <string>
#ifdef _WIN32
#include <windows.h>
#endif
#include "rime_api.h"

int main(int argc, char** argv) {
  if (argc < 4) return 2;
#ifdef _WIN32
  // RIME_DLL 指裝好的彼份 (比如小狼毫資料夾), 依賴嘛對彼个資料夾揣
  const char* path = std::getenv("RIME_DLL");
  HMODULE dll = LoadLibraryExA(path ? path : "rime.dll", nullptr, path ? LOAD_WITH_ALTERED_SEARCH_PATH : 0);
  if (!dll) return fprintf(stderr, "rime.dll: error %lu\n", GetLastError()), 3;
  RimeApi* rime = reinterpret_cast<RimeApi* (*)()>(GetProcAddress(dll, "rime_get_api"))();
#else
  RimeApi* rime = rime_get_api();
#endif
  RIME_STRUCT(RimeTraits, traits);
  traits.shared_data_dir = argv[1];
  traits.user_data_dir = argv[2];
  traits.distribution_name = "check";
  traits.distribution_code_name = "check";
  traits.distribution_version = "1";
  traits.app_name = "rime.phah-check";
  rime->setup(&traits);
  rime->initialize(&traits);
  if (rime->start_maintenance(True)) rime->join_maintenance_thread();
  RimeSessionId session = rime->create_session();
  if (!rime->select_schema(session, "phah_taibun")) return fprintf(stderr, "no schema\n"), 4;
  rime->set_option(session, "hanlo_manual", True);
  printf("librime %s\n", rime->get_version());
  for (int i = 3; i < argc; ++i) {
    rime->clear_composition(session);
    for (const char* k = argv[i]; *k; ++k) rime->process_key(session, *k, 0);
    RIME_STRUCT(RimeContext, context);
    rime->get_context(session, &context);
    printf("%s", argv[i]);
    for (int c = 0; c < context.menu.num_candidates; ++c) printf("\t%s", context.menu.candidates[c].text);
    printf("\n");
    rime->free_context(&context);
  }
  rime->destroy_session(session);
  rime->finalize();
  return 0;
}
