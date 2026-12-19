---
title: 預測功能安裝：Windows、macOS、Linux、Android kah 網頁
date: 2026-12-18
tags: [教學, 輸入法]
summary: 預測下一个詞愛 librime-predict 外掛。Windows、macOS、Android 內建；Linux 看發行版，安裝腳本會問你；Debian／Ubuntu 無套件，教你按怎家己編。
order: 8
---

## 先看有外掛無

預測功能有兩部分：**資料**（`phah_taibun_predict.db`，寫台文ē附）kah**外掛**（librime-predict，Rime 家己ê部分）。無外掛，寫台文照常ē使，kan-na無預測，mā bē出錯誤。

| 平台 | 外掛 | 你ài做siánn-mih |
|---|---|---|
| Windows（小狼毫 0.16 以上） | 內含 | 免，裝寫台文就有；khah舊ê版本安裝腳本ē問beh升級無 |
| macOS（鼠鬚管 0.18 以上） | 內含 | 免，裝寫台文就有；khah舊ê版本安裝腳本ē問beh升級無 |
| Android（Trime） | 內含 | 免，一鍵包已經附 `.db` |
| Fedora | 獨立套件 `librime-predict` | 安裝腳本ē問，iah是家己裝 |
| Alpine | 獨立套件 `librime-plugin-predict` | 仝上 |
| Arch、Manjaro | `librime` 內建 | 更新 librime |
| Debian、Ubuntu、Linux Mint | **無打包** | 家己編，安裝腳本ē問，詳見後壁 |
| openSUSE | **無打包**（octagram mā無） | 家己編，安裝腳本ē問 |
| Void、Gentoo、NixOS 等 | 安裝腳本無支援 | 照 librime-predict ê說明家己編 |
| 網頁試拍 | 引擎有另外編入 | 免 |

## Linux：安裝腳本ē問你

執行 `./install.sh`，揣無外掛ê時，腳本ē顯示：

```
[提示] 揣無 librime-predict 外掛：無「預測下一个詞」（輸入法照常會使）
       欲安裝無？需要輸入 sudo 密碼 (Y/n)：
```

- 揀 Y（直接 Enter）：Fedora、Alpine 用套件管理員裝；Debian／Ubuntu、openSUSE 先裝編譯工具，koh家己編。
- 揀 n：略過，後擺欲裝，腳本有印指令。
- 用管線（`curl ... | bash`）執行，無法度問，kan-na印指令，bē家己執行 sudo。

裝好了後，fcitx5 ài重開（`fcitx5 -r -d`）iah是重新登入，外掛tsiah ē載入。

## Debian／Ubuntu：家己編（安裝腳本做ê代誌）

Debian kah Ubuntu kan-na打包 charcode、lua、octagram 三个外掛，無 predict。腳本做ê步驟如下，你mā ē-tàng手動做：

```bash
sudo apt-get install -y build-essential git curl librime-dev libx11-dev \
  libgoogle-glog-dev libgflags-dev libboost-dev libboost-locale-dev \
  libboost-regex-dev libyaml-cpp-dev libleveldb-dev libmarisa-dev libopencc-dev

TRIPLET=$(dpkg-architecture -qDEB_HOST_MULTIARCH)
nm -D /usr/lib/$TRIPLET/librime.so.1 | grep PluginManager   # ài有輸出

mkdir -p ~/build-predict && cd ~/build-predict
git clone --depth 1 https://github.com/rime/librime-predict.git
mkdir darts
curl -fsSL -o darts/darts.h \
  https://raw.githubusercontent.com/rime/librime/1.13.1/include/darts.h

cd librime-predict
g++ -shared -fPIC -std=c++17 -O2 -I ../darts -I /usr/include -I src \
  src/predict_module.cc src/predict_db.cc src/predictor.cc \
  src/predict_translator.cc src/predict_engine.cc \
  -L /usr/lib/$TRIPLET -lrime -lmarisa -lglog -o librime-predict.so
sudo install -D -m 0644 librime-predict.so \
  /usr/lib/$TRIPLET/rime-plugins/librime-predict.so
```

注意兩件代誌：

- **`-I ../darts` ài排tī `-I /usr/include` 頭前**。m̄是ê話，編譯器ē提著 Debian `darts` 套件ê原版 Darts（8 bytes/unit），外掛載入「成功」，逐擺查詢lóng揣無，koh無錯誤訊息。詳細原因看[預測詞庫按怎做](/articles/predict-data/)。
- **librime 升級了後，外掛ài重編**。外掛kah編譯ê時ê librime 綁做伙。

## 檢查有成功無

1. 重新部署，重開 fcitx5。
2. 拍 `tai-uan`，選「台灣」。
3. 候選區ē出現「的、人、教會…」。無，就看 Rime ê log（`~/.local/share/fcitx5/rime/rime.*.log`）有 `predictor` ê錯誤無。

## Windows、macOS、Android

- **Windows**：用[安裝包](/guide.html#/packaged-installers)裝，小狼毫官方 librime 有內含 predict。librime 1.10 起ê官方發行版tsiah編入 predict，小狼毫 0.16 起用 librime 1.11；PowerShell 安裝腳本若看tio̍h khah舊ê小狼毫，ē問beh用 `winget upgrade --id Rime.Weasel -e` 升級無。
- **macOS**：鼠鬚管 CHANGELOG 寫明「本安裝包含 lua、octagram、predict 三个外掛」，鼠鬚管 0.18 起用 librime 1.11。安裝腳本若看tio̍h khah舊ê鼠鬚管，ē問beh用 `brew upgrade --cask squirrel-app` 升級無。
- **Android**：Trime ê建置設定有 `librime-predict`，一鍵包已經附 `phah_taibun_predict.db`。

Windows kah macOS 阮是照官方發行版ê內容判斷，猶無用逐个版本ê真機器試過。若你tī自己ê機器上試過（成功iah是失敗），歡迎tī專案ê Issues 講一聲。

## 網頁試拍

網頁試拍（<https://taigi.anatomind.com/try/>）kah瀏覽器擴充功能，免做任何代誌。引擎（My RIME）有重新編譯，kā librime-predict 編入去，`.db` mā包tī資料包內底。

網頁版kah桌面版有一點無仝：預測選單開著ê時，Enter kan-na kā選單收起來，ài koh按一擺tsiah換行。

## 參考

- librime-predict：<https://github.com/rime/librime-predict>
- 預測功能介紹：[預測下一个詞](/articles/predict/)
- Debian 上編 predict 外掛ê社群經驗：[rime/home 討論串 #2174](https://github.com/orgs/rime/discussions/2174)
