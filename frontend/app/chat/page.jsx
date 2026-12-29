"use client";

import { useEffect, useRef, useState } from "react";

// Set in Vercel's project env vars for production (points at the Render
// backend). Falls back to the local FastAPI dev server.
const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

// Interim lead-capture path while publish/payment isn't fully automated yet:
// let the client message us directly, preview link in hand, so a sale isn't
// lost just because the last step still needs a human.
const BUSINESS_WHATSAPP = "351910658270";

function getCookie(name) {
  if (typeof document === "undefined") return null;
  const m = document.cookie.match(new RegExp("(?:^|; )" + name + "=([^;]*)"));
  return m ? decodeURIComponent(m[1]) : null;
}

function setCookie(name, value, days) {
  const d = new Date();
  d.setTime(d.getTime() + days * 24 * 60 * 60 * 1000);
  // domain=.senneweb.online so the marketing site and this chat app (a
  // subdomain) share the same cached geo lookup instead of each doing its own.
  document.cookie =
    `${name}=${encodeURIComponent(value)};expires=${d.toUTCString()};` +
    `path=/;domain=.senneweb.online;SameSite=Lax`;
}

// Market resolution, in priority order: (1) explicit ?market= param — set when
// the marketing site's /br page links here, the most reliable signal; (2) the
// sw_geo cookie the marketing site's own geo-redirect script already set;
// (3) last resort for a visitor who skipped both (direct/bookmarked link):
// the same ipapi.co lookup the marketing site uses, cached the same way.
async function resolveMarket() {
  if (typeof window === "undefined") return "pt";
  const qp = new URLSearchParams(window.location.search).get("market");
  if (qp === "br" || qp === "pt") return qp;
  const cached = getCookie("sw_geo");
  if (cached) return cached === "BR" ? "br" : "pt";
  try {
    const r = await fetch("https://ipapi.co/json/");
    const d = await r.json();
    const country = d && d.country_code ? d.country_code : "";
    if (country) setCookie("sw_geo", country, 30);
    return country === "BR" ? "br" : "pt";
  } catch {
    return "pt";
  }
}

export default function ChatPage() {
  const [messages, setMessages] = useState([]); // { who: "bot" | "user", text }
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [done, setDone] = useState(false);
  const [previewUrl, setPreviewUrl] = useState(null);
  const [publishing, setPublishing] = useState(false);
  const [publishedUrl, setPublishedUrl] = useState(null);
  const [error, setError] = useState(null);
  const [field, setField] = useState(null); // which brief field this turn asks about
  const [preparing, setPreparing] = useState(false); // answering the interview's last question (slow: builds the site)
  const [color1, setColor1] = useState("#1e5fa8");
  const [color2, setColor2] = useState("#f5a524");

  const started = useRef(false);
  const threadRef = useRef(null);
  const msgsRef = useRef(null);
  const marketRef = useRef("pt");

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    resolveMarket().then((market) => {
      marketRef.current = market;
      sendTurn("");
    });
  }, []);

  useEffect(() => {
    // Scroll only the chat's own message list, never the page — scrollIntoView
    // would also drag the whole page down to follow it.
    const el = msgsRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages, loading]);

  // Render's free tier sleeps the backend after inactivity; the first request
  // after that can take 30-50s to wake it up and sometimes fails outright
  // before it's ready. Retry a few times with backoff instead of leaving the
  // first-time visitor stuck on a bare "failed to fetch".
  const WAKE_RETRY_DELAYS_MS = [4000, 10000, 18000];

  async function sendTurn(text, attempt = 0) {
    setLoading(true);
    setError(null);
    const isFirstCall = !threadRef.current;
    try {
      const res = await fetch(`${API}/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          thread_id: threadRef.current,
          message: text,
          ...(threadRef.current ? {} : { market: marketRef.current }),
        }),
      });
      if (!res.ok) throw new Error("Não consegui falar com o assistente. Tenta novamente.");
      const data = await res.json();
      threadRef.current = data.thread_id;
      setMessages((m) => [
        ...m,
        ...(text ? [{ who: "user", text }] : []),
        { who: "bot", text: data.reply },
      ]);
      setField(data.field);
      if (data.done) {
        setDone(true);
        setPreviewUrl(data.preview_url);
      }
      setLoading(false);
      setPreparing(false);
    } catch (e) {
      if (isFirstCall && attempt < WAKE_RETRY_DELAYS_MS.length) {
        setTimeout(() => sendTurn(text, attempt + 1), WAKE_RETRY_DELAYS_MS[attempt]);
        return; // keep "loading" on — still trying, not a final failure yet
      }
      setError(e.message);
      setLoading(false);
      setPreparing(false);
    }
  }

  function handleSend() {
    const text = input.trim();
    if (!text || loading || done) return;
    setInput("");
    setPreparing(field === "wants_whatsapp");
    sendTurn(text);
  }

  function handleConfirmColors() {
    if (loading || done) return;
    sendTurn(`${color1}, ${color2}`);
  }

  async function handlePublish() {
    setPublishing(true);
    setError(null);
    try {
      const res = await fetch(`${API}/publish`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ thread_id: threadRef.current }),
      });
      if (!res.ok) throw new Error("Não consegui publicar o site. Tenta novamente.");
      const data = await res.json();
      setPublishedUrl(data.url);
    } catch (e) {
      setError(e.message);
    } finally {
      setPublishing(false);
    }
  }

  return (
    <>
      <header>
        <div className="wrap nav">
          <div className="brand">
            <span className="mark">S</span>SenneWeb AI
          </div>
          <a className="btn btn-primary" href="https://senneweb.online">
            Voltar
          </a>
        </div>
      </header>

      <section className="chathero">
        <div className="wrap grid">
          <div>
            <span className="eyebrow">Criação de sites profissionais</span>
            <h1>
              Cria o teu site <span className="hl">a conversar</span> connosco.
            </h1>
            <p className="lead">
              Responde a algumas perguntas ao nosso assistente e recebe uma
              pré-visualização real do teu site, pronta para aprovares.
            </p>
            <div className="pts">
              <span>
                <i className="dot">1</i> Conta-nos sobre o teu negócio
              </span>
              <span>
                <i className="dot">2</i> Recebe uma pré-visualização à tua medida
              </span>
              <span>
                <i className="dot">3</i> Aprova, e publicamos por ti
              </span>
            </div>
          </div>

          <div className="chat-card">
            <div className="chat-head">
              <span className="av">S</span>
              <div>
                <b>Assistente SenneWeb</b>
                <small>online</small>
              </div>
            </div>

            <div className="msgs" ref={msgsRef}>
              {messages.map((m, i) => (
                <div key={i} className={`msg ${m.who}`}>
                  {m.text}
                </div>
              ))}
              {loading && (
                <div className="msg bot typing">{preparing ? "a preparar o teu site…" : "a escrever…"}</div>
              )}
            </div>

            {!done ? (
              <>
                {field === "colors" && (
                  <div className="color-picker-row">
                    <label className="color-field">
                      <span>Cor principal</span>
                      <span className="swatch-input">
                        <input
                          type="color"
                          value={color1}
                          onChange={(e) => setColor1(e.target.value)}
                          aria-label="Cor principal"
                        />
                        <input
                          type="text"
                          value={color1}
                          onChange={(e) => setColor1(e.target.value)}
                          maxLength={7}
                        />
                      </span>
                    </label>
                    <label className="color-field">
                      <span>Cor secundária</span>
                      <span className="swatch-input">
                        <input
                          type="color"
                          value={color2}
                          onChange={(e) => setColor2(e.target.value)}
                          aria-label="Cor secundária"
                        />
                        <input
                          type="text"
                          value={color2}
                          onChange={(e) => setColor2(e.target.value)}
                          maxLength={7}
                        />
                      </span>
                    </label>
                    <button
                      className="btn btn-primary color-confirm"
                      onClick={handleConfirmColors}
                      disabled={loading}
                    >
                      Usar estas cores
                    </button>
                  </div>
                )}
                <div className="chat-input">
                  <input
                    value={input}
                    onChange={(e) => setInput(e.target.value)}
                    onKeyDown={(e) => e.key === "Enter" && handleSend()}
                    placeholder={
                      field === "colors" ? "...ou escreve o nome das cores" : "Escreve a tua resposta..."
                    }
                    aria-label="A tua resposta"
                    disabled={loading}
                    autoComplete="off"
                  />
                  <button onClick={handleSend} disabled={loading || !input.trim()}>
                    Enviar
                  </button>
                </div>
              </>
            ) : (
              <div className="chat-done">
                {previewUrl && (
                  <a className="btn btn-ghost-chat" href={`${API}${previewUrl}`} target="_blank" rel="noopener noreferrer">
                    Ver pré-visualização
                  </a>
                )}
                {previewUrl && (
                  <a
                    className="btn btn-whatsapp"
                    href={`https://wa.me/${BUSINESS_WHATSAPP}?text=${encodeURIComponent(
                      `Olá! Acabei de criar uma pré-visualização do meu site: ${API}${previewUrl} — gostava de avançar.`
                    )}`}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    Falar no WhatsApp
                  </a>
                )}
                {!publishedUrl ? (
                  <button className="btn btn-primary" onClick={handlePublish} disabled={publishing}>
                    {publishing ? "A publicar..." : "Aprovar e publicar o meu site"}
                  </button>
                ) : (
                  <>
                    <a className="btn btn-primary" href={publishedUrl} target="_blank" rel="noopener noreferrer">
                      Ver o meu site publicado →
                    </a>
                    <p className="edit-note">
                      O site já está no ar. Para pedires alguma alteração agora, fala com o nosso suporte.
                    </p>
                  </>
                )}
              </div>
            )}
          </div>
        </div>
      </section>

      {error && <p className="chat-error">{error}</p>}

      <section className="pricing">
        <div className="wrap">
          <div className="pcard">
            <span className="eyebrow">Preço simples e transparente</span>
            <div className="price">59,90€</div>
            <div className="permo">
              arranque único · depois <b>8,90€/mês</b>
            </div>
            <ul className="incl">
              <li>Design à medida do teu negócio</li>
              <li>Textos pensados para vender</li>
              <li>Perfeito no telemóvel</li>
              <li>Botão de WhatsApp</li>
              <li>SEO base para aparecer no Google</li>
              <li>Alojamento, domínio e SSL</li>
              <li>Backups e atualizações de segurança</li>
              <li>Pequenas alterações e suporte</li>
            </ul>
            <p className="permo" style={{ marginTop: "1.4rem", fontSize: ".85rem" }}>
              A mensalidade mantém o site online: se cancelares, o site fica offline.
            </p>
          </div>
        </div>
      </section>

      <div className="note">A tua pré-visualização só é publicada depois de aprovares.</div>

      <footer>SenneWeb AI · {new Date().getFullYear()}</footer>
    </>
  );
}
