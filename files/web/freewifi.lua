-- Free WiFi RPC backend for the GL.iNet web panel. Loaded by oui.rpc for admin
-- sessions only: visitor phone numbers never reach the guest network.
local cjson = require "cjson"
local M = {}

function M.get_status()
  local f = io.open("/tmp/freewifi/status.json", "r")
  local state = cjson.null
  if f then
    local ok, v = pcall(cjson.decode, f:read("*a"))
    f:close()
    if ok and type(v) == "table" then
      if type(v.visitors) ~= "table" or #v.visitors == 0 then v.visitors = cjson.empty_array end
      state = v
    end
  end
  return { now = os.time(), state = state }
end

return M
