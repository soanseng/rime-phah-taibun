# 網頁試拍引擎：My RIME 0.10.9（LibreService/my_rime c73ea17）＋ librime-octagram（組句搭配表）＋ librime-predict（預測下一个詞）。
# 官方 npm 版無 octagram、predict；這个映像照原版建置流程，干焦加這兩个外掛。
#   docker build -t phah-taibun-web-engine packaging/web-engine
#   id=$(docker create phah-taibun-web-engine)
#   for f in rime.js rime.wasm rime.data; do docker cp $id:/my_rime/public/$f <dist>/$f; done; docker rm $id
#   <dist>/worker.js 用 @libreservice/my-rime@0.10.9 npm 包的 dist/worker.js（原封不動）
#   uv run python scripts/build_web_playground.py --my-rime-dist <dist>
FROM node:20.4.0-bookworm
RUN apt update && apt install -y cmake ninja-build libboost-dev libboost-regex-dev \
    libyaml-cpp-dev libleveldb-dev libmarisa-dev libopencc-dev
RUN git clone https://github.com/emscripten-core/emsdk.git /emsdk && cd /emsdk \
    && ./emsdk install 3.1.63 && ./emsdk activate 3.1.63
RUN git clone https://github.com/LibreService/my_rime /my_rime && git -C /my_rime checkout c73ea172d28f07031ba87a1d71c4d2e1c8ba82a3
WORKDIR /my_rime
COPY my_rime-octagram.patch /tmp/
RUN git apply /tmp/my_rime-octagram.patch
# 內建方案干焦留 luna_pinyin＋stroke（產生內建 default.yaml 用）；網頁試拍家己載寫台文方案
RUN node -e "const fs=require('fs');const s=JSON.parse(fs.readFileSync('schemas.json'));const k=s.filter(x=>['luna_pinyin','stroke'].includes(x.id));for(const x of k){if(x.family)x.family=x.family.filter(f=>!f.disabled)}fs.writeFileSync('schemas.json',JSON.stringify(k,null,2))"
RUN npm i -g pnpm@8 && pnpm i && pnpm run submodule
RUN git clone https://github.com/lotem/librime-octagram /my_rime/librime-octagram \
    && git -C /my_rime/librime-octagram checkout 57d18b9f58e5284bd891d559f6bdd16cf60341e9 \
    && sed -i 's/option(BUILD_TOOLS "Build tools" ON)/option(BUILD_TOOLS "Build tools" OFF)/' /my_rime/librime-octagram/CMakeLists.txt
RUN git clone https://github.com/rime/librime-predict /my_rime/librime-predict \
    && git -C /my_rime/librime-predict checkout 920bd41ebf6f9bf6855d14fbe80212e54e749791 \
    && sed -i 's/option(BUILD_TOOLS "Build tools" ON)/option(BUILD_TOOLS "Build tools" OFF)/' /my_rime/librime-predict/CMakeLists.txt
# 預測下一个詞 (librime-predict) 的選單無預編輯字串 (composition.length == 0)：原版 api.cpp 無共候選回報予前端，
# 愛改做「有候選就回報」。
RUN sed -i 's/if (context.composition.length > 0) {/if (context.composition.length > 0 || context.menu.num_candidates > 0) {/' /my_rime/wasm/api.cpp \
    && grep -q 'context.menu.num_candidates > 0) {' /my_rime/wasm/api.cpp
RUN export PATH="$PATH:/emsdk/upstream/emscripten" && pnpm run native && pnpm run schema && pnpm run lib && pnpm run wasm
