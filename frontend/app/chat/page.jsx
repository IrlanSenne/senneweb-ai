"use client";

import { useEffect, useRef, useState } from "react";

// Set in Vercel's project env vars for production (points at the Render
// backend). Falls back to the local FastAPI dev server.
const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

// Interim lead-capture path while publish/payment isn't fully automated yet:
// let the client message us directly, preview link in hand, so a sale isn't
// lost just because the last step still needs a human.
const BUSINESS_WHATSAPP = "351910658270";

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
  const [editing, setEditing] = useState(false); // mid a post-preview edit exchange
  const [preparing, setPreparing] = useState(false); // answering the interview's last question (slow: builds the site)
  const [color1, setColor1] = useState("#1e5fa8");
  const [color2, setColor2] = useState("#f5a524");

  const started = useRef(false);
  const threadRef = useRef(null);
  const msgsRef = useRef(null);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    sendTurn("");
  }, []);

  useEffect(() => {
    // Scroll only the chat's own message list, never the page — scrollIntoView
    // would also drag the whole page down to follow it.
    const el = msgsRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages, loading]);

  async function sendTurn(text) {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${API}/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ thread_id: threadRef.current, message: text }),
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
      setEditing(data.editing);
      if (data.done) {
        setDone(true);
        setPreviewUrl(data.preview_url);
      }
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
      setPreparing(false);
    }
  }

  function handleSend() {
    const text = input.trim();
    if (!text || loading || (done && !editing)) return;
    setInput("");
    setPreparing(field === "wants_whatsapp");
    sendTurn(text);
  }

  function handleConfirmColors() {
    if (loading || (done && !editing)) return;
    sendTurn(`${color1}, ${color2}`);
  }

  function handleEditClick() {
    if (loading || publishedUrl) return;
    sendTurn("__EDIT__");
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

            {!done || editing ? (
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
                {!publishedUrl && (
                  <button className="btn btn-ghost-chat" onClick={handleEditClick} disabled={loading}>
                    Editar
                  </button>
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
