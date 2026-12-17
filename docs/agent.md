# AI agent 台文檢查（taigi-check）

予 AI agent 檢查佮修正台文。Agent 寫好的文章、Word、簡報、社群發文，交出去進前先檢查一擺：拼寫、推薦用字、華語直譯、華語句式，攏會列出來，大部分附建議寫法。

規則佮詞典佮網站的[寫作檢查](https://taigi.anatomind.com/check/)仝一份，網站改，agent 嘛綴咧改。

![taigi-check 一頁說明](agent-card.png)

## 會當做啥

| 功能 | 說明 |
|---|---|
| 檢查 | 列出逐條問題：第幾逝、第幾字、分類、說明、建議寫法 |
| 修正 | 套用建議，會使干焦套用指定的分類 |
| 漢羅 → 羅馬字 | 漢字轉台羅（TL）佮白話字（POJ） |
| 羅馬字 → 漢羅 | 實驗性，同音詞愛人檢查 |
| 台語能力小考 | 考 agent 家己的台語：華語→台語、漢字→台羅、台羅→漢字，改分了後講哪一種工作愛靠工具 |

會當處理的內容：Markdown、純文字、Word（.docx）、PowerPoint（.pptx）、社群發文、agent 家己生成的台文。Word 佮 PowerPoint 愛有 [officecli](https://github.com/iOfficeAI/OfficeCli)，agent 會用伊提文字、改原文，字型格式袂走。

## 揀寫法

共 agent 講你欲用佗一款寫法，伊會照彼款檢查。

| 寫法 | 參數 | 檢查標準 |
|---|---|---|
| 漢字為主（預設） | `hanji` | 教育部推薦用字 |
| 漢羅混寫 | `hanlo` | 李江却基金會（LKK）漢羅用字：虛詞、無適當漢字的詞寫羅馬字 |
| 全羅・台羅 | `tl` | 羅馬字統一做台羅；文中的漢字建議改做台羅 |
| 全羅・白話字 | `poj` | 羅馬字統一做白話字；文中的漢字建議改做白話字 |

例：「我欲去食飯」用 `tl` 檢查，建議改做「Guá-beh khì tsia̍h-pn̄g」；用 `poj` 是「Góa-beh khì chia̍h-pn̄g」。

## 三種裝法

| 裝法 | 適合 | 愛有 |
|---|---|---|
| **離線包** `taigi-check.zip` | claude.ai、ChatGPT 等網頁版 agent（Skill 上傳）；無網路的電腦 | 無；規則佮詞典攏包佇內底（約 2.4 MB） |
| **Skill 資料夾** | Claude Code、Codex、Gemini CLI 等會當跑指令的 agent | Node.js 20.19+ 抑是 Bun |
| **MCP server** | Claude Desktop、Cursor、VS Code、Codex 等支援 MCP 的程式 | Node.js 20.19+ |

- 離線包：佇 [GitHub Releases](https://github.com/soanseng/rime-phah-taibun/releases/latest) 下載 `taigi-check.zip`。嘛會使家己做：`node agent/taigi-check/scripts/taigi.mjs bundle dist/taigi-check`。
- Skill 資料夾：干焦複製 repo 內底的 `agent/taigi-check/`。頭一擺執行會對 taigi.anatomind.com 下載規則佮詞典（約 10 MB）到 `~/.cache/taigi-check/`，了後一工上濟檢查一擺有更新無。
- 免費：下載的是網站的靜態檔，無收費；MCP 佮檢查攏佇你家己的電腦跑，無經過任何伺服器。

下面的 `/路徑/taigi-check` 換做你囥 taigi-check 資料夾的完整路徑（JSON 設定檔袂認 `~`）。Windows 路徑寫做 `C:\\Users\\你\\taigi-check\\scripts\\mcp.mjs`。

## 逐个 agent 的設定

### Claude Code

```bash
# Skill（建議）
cp -r agent/taigi-check ~/.claude/skills/taigi-check

# 抑是 MCP
claude mcp add taigi-check -- node ~/.claude/skills/taigi-check/scripts/mcp.mjs
```

### Claude Desktop

設定 → Developer → Edit Config，佇 `claude_desktop_config.json` 加：

```json
{
  "mcpServers": {
    "taigi-check": {
      "command": "node",
      "args": ["/路徑/taigi-check/scripts/mcp.mjs"]
    }
  }
}
```

重開 Claude Desktop。

### claude.ai（網頁版）

1. 下載離線包 `taigi-check.zip`。
2. Customize → Skills → 上傳 zip。需要 Pro、Max、Team 抑是 Enterprise 方案，而且愛開「程式碼執行」（code execution）。
3. 對話內底講「用 taigi-check 檢查這篇台文」。

### ChatGPT

- **網頁版／手機**：Skill 上傳干焦 Business、Enterprise、Edu 方案有。Plugins → Skills → Add → Upload from your computer，上傳離線包 `taigi-check.zip`。
- **網頁版的 MCP connector** 干焦接受網路上的 HTTPS 伺服器。本專案無提供（Cloudflare 免費方案跑袂起來），所以網頁版請用 Skill，抑是直接用[寫作檢查網頁](https://taigi.anatomind.com/check/)。
- **ChatGPT 桌面版的 Codex、Codex CLI**：看下面 Codex。

### Codex（CLI、IDE、ChatGPT 桌面版）

```bash
# Skill
mkdir -p ~/.agents/skills && cp -r agent/taigi-check ~/.agents/skills/taigi-check
```

MCP 佇 `~/.codex/config.toml` 加：

```toml
[mcp_servers.taigi-check]
command = "node"
args = ["/路徑/taigi-check/scripts/mcp.mjs"]
```

### Cursor

`~/.cursor/mcp.json`（全部專案）抑是專案內的 `.cursor/mcp.json`：

```json
{
  "mcpServers": {
    "taigi-check": { "command": "node", "args": ["/路徑/taigi-check/scripts/mcp.mjs"] }
  }
}
```

### VS Code（GitHub Copilot agent 模式）

專案內的 `.vscode/mcp.json`：

```json
{
  "servers": {
    "taigi-check": { "type": "stdio", "command": "node", "args": ["/路徑/taigi-check/scripts/mcp.mjs"] }
  }
}
```

### Gemini CLI

Skill 複製到 `~/.gemini/skills/taigi-check`（抑是 `~/.agents/skills/`）。MCP 佇 `~/.gemini/settings.json` 加：

```json
{
  "mcpServers": {
    "taigi-check": { "command": "node", "args": ["/路徑/taigi-check/scripts/mcp.mjs"] }
  }
}
```

### Meta Muse

- **Muse Code**：Skill 囥佇 `.agents/skills/taigi-check/`；伊嘛會當對 `.claude/skills/` 匯入已經裝佇 Claude Code 的 skill。
- **Muse App**：connector 愛網路上的 MCP 網址，本專案無提供；請用 Muse Code，抑是[寫作檢查網頁](https://taigi.anatomind.com/check/)。

### 其他 agent

- 支援 MCP stdio 的（Windsurf、Cline、omp 等）：指令攏仝款，`node /路徑/taigi-check/scripts/mcp.mjs`。
- 支援 `SKILL.md` 的：共 `taigi-check/` 資料夾囥入去伊的 skills 目錄。
- 干焦會當跑指令的：叫伊執行下面的 CLI。
- 攏袂當裝的：共台文貼佇[寫作檢查網頁](https://taigi.anatomind.com/check/)。

## 按怎共 agent 講

裝好了後，用一般的話講就好：

- 「這篇 Markdown 用 taigi-check 檢查，拼寫佮用字直接改，華語句式列予我看。」
- 「共 簡報.pptx 的台文檢查一擺，用漢羅混寫的標準。」
- 「這份 Word 改做全羅白話字。」
- 「幫我寫一篇台語 FB 發文，寫好先用 taigi-check 檢查才予我。」

Agent 會：提文字 → 檢查 → 拼寫、用字這款機械的錯誤直接改 → 華語痕跡（文法、直譯）列出來予你決定 → 報告改幾條、略過啥物。

## 台語能力小考

用進前，會當先考 agent 的台語，知影伊寫的台文會當偌信任：

- 「用 taigi-check 考你的台語，報分數予我。」
- 「用 seed abc 考你的台語，每種 10 題。」（仝 seed 仝題目，會當佮別个 agent 比）

題目對教育部台語辭典的例句抽，三種題：

| 題 | 考啥 | 按怎算分 |
|---|---|---|
| `r` 漢字→台羅 | 讀音佮聲調 | 音節正確率（另外列無算聲調的） |
| `c` 台羅→漢字 | 看羅馬字寫漢字 | 字正確率 |
| `h` 華語→台語漢字 | 會曉講台語，抑是華語換字 | **無評分**：列答案、教典參考答案佮華語痕跡提示，愛人判讀 |

總分干焦算 `r`、`c` 兩項。華語→台語無評分，因為工具干焦會揣華語痕跡，看袂出意思著毋著：一句無關的台語，嘛會揣無痕跡。所以這份小考**證明袂出 agent 的台語翻譯可信**，翻譯愛家己看。

Agent 愛用家己的智識作答，毋通用檢查、轉換工具。改分了後會列出毋著的題目佮教典答案，閣講哪一種工作愛靠工具（例：標音低分 → 一律用 `roman` 轉，莫予 agent 家己標）。

幾个 AI 模型實際考的結果，見文章[AI 模型的台語考試](/articles/llm-taigi-2026-12/ ':ignore :target=_self')。

## MCP 工具

| 工具 | 參數 | 回傳 |
|---|---|---|
| `taigi_check` | `text`、`style`（hanji／hanlo／tl／poj）、`markdown`、`apply_fixes`、`cats` | 問題清單；`apply_fixes` 時閣有改好的全文 |
| `taigi_convert` | `text`、`to`（roman／han） | 台羅＋白話字，抑是漢羅 |
| `taigi_quiz` | `n`（每種題數，預設 5）、`seed` | 小考題目佮作答說明（無答案） |
| `taigi_quiz_score` | `quiz_id`、`answers`（{題號: 答案}） | 標音、羅→漢的分數、逐題教典答案、建議；華語→台語干焦列參考 |

## CLI

```bash
T=/路徑/taigi-check/scripts/taigi.mjs
node $T check 文章.md                       # 列問題
node $T check 文章.md --style tl --json     # 全羅台羅標準，JSON 輸出
node $T fix 文章.md --cats spelling,hanji --write   # 套用指定分類，寫回原檔
echo '我欲去食飯' | node $T roman           # 漢羅 → 台羅＋白話字
echo 'Guá beh khì tsia̍h-pn̄g' | node $T han  # 羅馬字 → 漢羅（實驗性）
node $T quiz --n 10 --seed abc              # 台語能力小考：出題
node $T quiz --score 答案.json              # 改分（{"quiz_id":…,"answers":{題號:答案}}）
```

| 選項 | 意思 |
|---|---|
| `--style hanji\|hanlo\|tl\|poj` | 寫法（見頂面） |
| `--md` | Markdown：略過程式碼、網址、HTML（`.md` 檔自動） |
| `--cats a,b` | `fix` 干焦套用遮的分類 |
| `--json` | `check`、`quiz` 輸出 JSON |
| `--write` | `fix` 寫回原檔 |
| `--refresh` | 馬上對網站更新規則佮詞典 |

分類：`style` 寫法（全羅）、`spelling` 拼寫、`syllable` 音節、`hyphen` 連字符、`hanji` 用字、`calque` 華語直譯／輕聲、`hoabun` 華語用字、`grammar` 華語句式、`legacy` 舊式寫法（干焦提醒）。

## 愛注意的

- 網址、email、@帳號自動略過。英文詞（see、API）會報做「音節」問題，agent 會略過。
- 華語句式、華語直譯是提醒，毋是一定錯：引用、專有名詞、刁故意寫華語的，莫改。
- 全羅的讀音用詞典預設讀音；多音字（例：欲 beh／io̍k）會列佇說明，愛人確認。
- 羅馬字 → 漢羅是實驗性的，同音詞（si：是、時、死）愛檢查。
- 詞典佮網站轉換工具仝一份，有包含非商用授權（CC BY-NC-SA，例：台日大辭典）的來源，**限非商業用途**。來源佮授權見[研究與資料來源](research.md)佮 [LICENSE](https://github.com/soanseng/rime-phah-taibun/blob/main/LICENSE)。
