-- 評測專用 filter (scripts/ranking_bench.py 佈署, 毋隨方案出貨): 共「涵蓋全部輸入」的
-- 候選寫入 BENCH_OUT: id, 類型, 引擎權重, 文字, 實際讀音。閣共 bench_context 抾入上屏紀錄。
local M = {}
local out = nil

function M.init(env)
  out = out or assert(io.open(os.getenv("BENCH_OUT"), "w"))
  env.mem = Memory(env.engine, env.engine.schema, "translator")
  env.conn = env.engine.context.property_update_notifier:connect(function(ctx, name)
    if name ~= "bench_context" then return end
    ctx.commit_history:clear()
    local text = ctx:get_property("bench_context")
    if text ~= "" then ctx.commit_history:push("phrase", text) end
  end)
end

function M.fini(env)
  env.conn:disconnect()
  if out then out:flush() end
end

function M.func(input, env)
  local ctx = env.engine.context
  local id = ctx:get_property("bench_id")
  local size = #ctx.input
  for cand in input:iter() do
    if id ~= "" and cand.start == 0 and cand._end == size then
      local genuine = cand:get_genuine()
      local weight, code = "", ""
      pcall(function()
        local entry = genuine:to_phrase().entry
        code = table.concat(env.mem:decode(entry.code), " ")
        weight = string.format("%.6f", entry.weight)
      end)
      out:write(table.concat({ id, genuine.type, weight, cand.text, code }, "\t"), "\n")
      out:flush()
    end
    yield(cand)
  end
end

return M
