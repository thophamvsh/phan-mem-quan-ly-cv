// Local synthetic sendMessage fixture, based on the existing Telegram caller.
const http = require("http");
http.createServer((req, res) => {
  if (req.method !== "POST" || req.url !== "/botTEST/sendMessage") {
    res.writeHead(501); return res.end("Not modelled");
  }
  let body = "";
  req.on("data", chunk => { body += chunk; });
  req.on("end", () => {
    const data = JSON.parse(body);
    if (!data.text || !data.chat_id) { res.writeHead(400); return res.end('{"ok":false}'); }
    if (data.chat_id === "timeout") return setTimeout(() => res.end('{"ok":true}'), 15000);
    if (data.chat_id === "html") { res.writeHead(502); return res.end("<h1>bad gateway</h1>"); }
    res.writeHead(data.chat_id === "denied" ? 403 : 200, {"Content-Type":"application/json"});
    res.end(JSON.stringify({ok: data.chat_id === "ok", result: {message_id: 1}}));
  });
}).listen(process.env.PORT || 4913);
