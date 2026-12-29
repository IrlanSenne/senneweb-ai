"use client";

import { useEffect, useRef, useState } from "react";

// Set in Vercel's project env vars for production (points at the Render
// backend). Falls back to the local FastAPI dev server.
const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export default function ChatPage() {
  const [messages, setMessages] = useState([]); // { who: "bot" | "user", text }
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [done, setDone] = useState(false);
  const [previewUrl, setPreviewUrl] = useState(null);
  const [publishing, setPublishing] = useState(false);
  const [publishedUrl, setPublishedUrl] = useState(null);
  const [error, setError] = useState(null);

  const started = useRef(false);
  const threadRef = useRef(null);
  const msgsEndRef = useRef(null);

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    sendTurn("");
  }, []);

  useEffect(() => {
    msgsEndRef.current?.scrollIntoView({ behavior: "smooth" });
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
      if (data.done) {
        setDone(true);
        setPreviewUrl(data.preview_url);
      }
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }

  function handleSend() {
    const text = input.trim();
    if (!text || loading || done) return;
    setInput("");
    sendTurn(text);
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
              Responde a algumas perguntas ao nosso assistente e vê a tua
              pré-visualização a aparecer aqui mesmo, em tempo real.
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

            <div className="msgs">
              {messages.map((m, i) => (
                <div key={i} className={`msg ${m.who}`}>
                  {m.text}
                </div>
              ))}
              {loading && <div className="msg bot typing">a escrever…</div>}
              <div ref={msgsEndRef} />
            </div>

            {!done ? (
              <div className="chat-input">
                <input
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && handleSend()}
                  placeholder="Escreve a tua resposta..."
                  aria-label="A tua resposta"
                  disabled={loading}
                  autoComplete="off"
                />
                <button onClick={handleSend} disabled={loading || !input.trim()}>
                  Enviar
                </button>
              </div>
            ) : (
              <div className="chat-done">
                {!publishedUrl ? (
                  <button className="btn btn-primary" onClick={handlePublish} disabled={publishing}>
                    {publishing ? "A publicar..." : "Aprovar e publicar o meu site"}
                  </button>
                ) : (
                  <a className="btn btn-primary" href={publishedUrl} target="_blank" rel="noopener noreferrer">
                    Ver o meu site publicado →
                  </a>
                )}
              </div>
            )}
          </div>
        </div>
      </section>

      {error && <p className="chat-error">{error}</p>}

      {previewUrl && (
        <section className="preview-sec">
          <div className="wrap">
            <span className="eyebrow section-eyebrow">Pré-visualização em direto</span>
            <div className="preview-card">
              <iframe src={`${API}${previewUrl}`} title="Pré-visualização do site" />
            </div>
          </div>
        </section>
      )}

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
