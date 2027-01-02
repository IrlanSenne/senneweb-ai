"use client";

import { useEffect, useRef, useState } from "react";
import { track } from "@vercel/analytics";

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
  const [paymentCancelled, setPaymentCancelled] = useState(false);
  const [confirmingPayment, setConfirmingPayment] = useState(false);
  const [showCheckoutConfirm, setShowCheckoutConfirm] = useState(false);
  const [error, setError] = useState(null);
  const [waking, setWaking] = useState(false); // past the 1st retry: likely a cold start, not a quick hiccup
  const lastFailedTurnRef = useRef(null); // {text, displayText} so the retry button can replay the exact same turn
  const [field, setField] = useState(null); // which brief field this turn asks about
  const [options, setOptions] = useState([]); // this turn's clickable choices, if any
  const [otherMode, setOtherMode] = useState(false); // "Outro (escrever)" picked on business_type/pages — reveals free text
  const [phoneCode, setPhoneCode] = useState("+351");
  const [phoneNumber, setPhoneNumber] = useState("");
  const [summary, setSummary] = useState(null); // structured brief, set once done=True
  const [preparing, setPreparing] = useState(false); // answering the interview's last question (slow: builds the site)
  const [checkingDomain, setCheckingDomain] = useState(false); // answering the "domain" question (live Hostinger check)
  const [color1, setColor1] = useState("#1e5fa8");
  const [color2, setColor2] = useState("#f5a524");
  const [market, setMarket] = useState("pt");
  const [logoFile, setLogoFile] = useState(null);
  const [uploadingLogo, setUploadingLogo] = useState(false);
  const [photoFiles, setPhotoFiles] = useState([]);
  const [uploadingPhotos, setUploadingPhotos] = useState(false);

  const started = useRef(false);
  const threadRef = useRef(null);
  const msgsRef = useRef(null);
  const marketRef = useRef("pt");
  const isBr = market === "br";

  // Static page chrome (hero, pricing card, buttons...) isn't LLM content, so
  // it's never sent by the backend — it must branch on the resolved market
  // right here, same as the geo-redirected marketing site's /br page.
  const copy = isBr
    ? {
        back: "Voltar",
        backHref: "https://senneweb.online/br",
        heroEyebrow: "Criação de sites profissionais com IA",
        heroTitleLead: "Crie seu site",
        heroTitleHl: "conversando",
        heroTitleTail: "com a gente.",
        heroLead:
          "Responda a algumas perguntas do nosso assistente e receba uma pré-visualização real do seu site, pronta pra você aprovar.",
        pt1: "Conte pra gente sobre o seu negócio",
        pt2: "Receba uma pré-visualização sob medida",
        pt3: "Aprove, e a gente publica pra você",
        typingPreparing: "preparando seu site…",
        typingWriting: "escrevendo…",
        typingDomain: "verificando a disponibilidade do seu domínio…",
        typingWaking: "o assistente estava dormindo, só um instante pra acordar…",
        retryButton: "Tentar de novo",
        wakeFailed: "O assistente está demorando demais. Tenta de novo em alguns segundos.",
        colorsPlaceholder: "...ou escreva o nome das cores",
        logoPlaceholder: "...ou escreva as cores, se preferir não enviar logo agora",
        inputPlaceholder: "Escreva sua resposta...",
        inputAriaLabel: "Sua resposta",
        selectPlaceholder: "Escolha uma opção…",
        otherOption: "Outro (escrever)",
        phonePlaceholder: "912 345 678",
        useColors: "Usar essas cores",
        logoLabel: "Seu logotipo",
        sendLogo: "Enviar logotipo",
        sendingLogo: "Enviando...",
        logoSentMsg: "Enviei meu logotipo.",
        logoError: "Não consegui enviar o logotipo. Tente novamente.",
        photosPlaceholder: "...ou escreva 'sem fotos' pra usar só as nossas",
        photosLabel: "Suas fotos (até 3)",
        sendPhotos: "Enviar fotos",
        sendingPhotos: "Enviando...",
        photosSentMsg: "Enviei minhas fotos.",
        photosError: "Não consegui enviar as fotos. Tente novamente.",
        send: "Enviar",
        viewPreview: "Ver pré-visualização",
        waMessage: (url) =>
          `Olá! Acabei de criar uma pré-visualização do meu site: ${url} — gostaria de seguir em frente.`,
        waButton: "Falar no WhatsApp",
        publishing: "Publicando...",
        publish: "Aprovar e publicar meu site",
        viewPublished: "Ver meu site publicado →",
        publishedNote: "O site já está no ar. Para pedir alguma alteração agora, fale com nosso suporte.",
        preparingPayment: "Preparando o pagamento...",
        confirmingPayment: "Pagamento confirmado! Publicando seu site...",
        paymentCancelled: "Pagamento cancelado. Você pode tentar de novo quando quiser.",
        checkoutError: "Não consegui iniciar o pagamento. Tente novamente.",
        confirmTitle: "Confirme antes de pagar",
        confirmBusiness: "Negócio",
        confirmDomain: "Domínio escolhido",
        confirmDomainNone: "ainda não escolhido",
        confirmColors: "Cores",
        confirmPages: "Páginas",
        confirmSiteLine: "Criação do site",
        confirmDomainLine: "Domínio (1º ano)",
        confirmTotal: "Total a pagar agora",
        confirmMonthlyNote: (monthly) =>
          `Daqui a 30 dias começa a mensalidade de ${monthly} (hospedagem e manutenção) — cobrada automaticamente todo mês a partir daí, até você cancelar.`,
        confirmPriceLabel: "Valor a pagar agora:",
        confirmButton: "Confirmar e ir para o pagamento",
        confirmCancel: "Voltar",
        pricingEyebrow: "Preço simples e transparente",
        price: "R$149",
        priceNote: "",
        permoHtml: (
          <>
            pagamento único · depois <b>R$14,90/mês</b>
          </>
        ),
        incl: [
          "Design sob medida pro seu negócio",
          "Textos pensados para vender",
          "Perfeito no celular",
          "Botão de WhatsApp",
          "SEO base para aparecer no Google",
          "Hospedagem, domínio e SSL",
          "Backups e atualizações de segurança",
          "Pequenos ajustes e suporte",
        ],
        pricingFootnote: "A mensalidade mantém o site no ar: se você cancelar, o site sai do ar.",
        bottomNote: "Sua pré-visualização só é publicada depois que você aprovar.",
      }
    : {
        back: "Voltar",
        backHref: "https://senneweb.online",
        heroEyebrow: "Criação de sites profissionais com IA",
        heroTitleLead: "Cria o teu site",
        heroTitleHl: "a conversar",
        heroTitleTail: "connosco.",
        heroLead:
          "Responde a algumas perguntas ao nosso assistente e recebe uma pré-visualização real do teu site, pronta para aprovares.",
        pt1: "Conta-nos sobre o teu negócio",
        pt2: "Recebe uma pré-visualização à tua medida",
        pt3: "Aprova, e publicamos por ti",
        typingPreparing: "a preparar o teu site…",
        typingWriting: "a escrever…",
        typingDomain: "a verificar a disponibilidade do teu domínio…",
        typingWaking: "o assistente estava a dormir, só um instante a acordar…",
        retryButton: "Tentar de novo",
        wakeFailed: "O assistente está a demorar demais. Tenta de novo daqui a uns segundos.",
        colorsPlaceholder: "...ou escreve o nome das cores",
        logoPlaceholder: "...ou escreve as cores, se preferires não enviar logótipo agora",
        inputPlaceholder: "Escreve a tua resposta...",
        inputAriaLabel: "A tua resposta",
        selectPlaceholder: "Escolhe uma opção…",
        otherOption: "Outro (escrever)",
        phonePlaceholder: "912 345 678",
        useColors: "Usar estas cores",
        logoLabel: "O teu logótipo",
        sendLogo: "Enviar logótipo",
        sendingLogo: "A enviar...",
        logoSentMsg: "Enviei o meu logótipo.",
        logoError: "Não consegui enviar o logótipo. Tenta novamente.",
        photosPlaceholder: "...ou escreve 'sem fotos' para usar só as nossas",
        photosLabel: "As tuas fotos (até 3)",
        sendPhotos: "Enviar fotos",
        sendingPhotos: "A enviar...",
        photosSentMsg: "Enviei as minhas fotos.",
        photosError: "Não consegui enviar as fotos. Tenta novamente.",
        send: "Enviar",
        viewPreview: "Ver pré-visualização",
        waMessage: (url) =>
          `Olá! Acabei de criar uma pré-visualização do meu site: ${url} — gostava de avançar.`,
        waButton: "Falar no WhatsApp",
        publishing: "A publicar...",
        publish: "Aprovar e publicar o meu site",
        viewPublished: "Ver o meu site publicado →",
        publishedNote: "O site já está no ar. Para pedires alguma alteração agora, fala com o nosso suporte.",
        preparingPayment: "A preparar o pagamento...",
        confirmingPayment: "Pagamento confirmado! A publicar o teu site...",
        paymentCancelled: "Pagamento cancelado. Podes tentar outra vez quando quiseres.",
        checkoutError: "Não consegui iniciar o pagamento. Tenta novamente.",
        confirmTitle: "Confirma antes de pagar",
        confirmBusiness: "Negócio",
        confirmDomain: "Domínio escolhido",
        confirmDomainNone: "ainda não escolhido",
        confirmColors: "Cores",
        confirmPages: "Páginas",
        confirmSiteLine: "Criação do site (IVA incluído)",
        confirmDomainLine: "Domínio (1º ano, IVA incluído)",
        confirmTotal: "Total a pagar agora",
        confirmMonthlyNote: (monthly) =>
          `Daqui a 30 dias começa a mensalidade de ${monthly} (alojamento e manutenção) — cobrada automaticamente todos os meses a partir daí, até cancelares.`,
        confirmPriceLabel: "Valor a pagar agora:",
        confirmButton: "Confirmar e ir para o pagamento",
        confirmCancel: "Voltar",
        pricingEyebrow: "Preço simples e transparente",
        price: "59,90€",
        priceNote: "IVA incluído",
        permoHtml: (
          <>
            arranque único · depois <b>8,90€/mês</b> (IVA incluído)
          </>
        ),
        incl: [
          "Design à medida do teu negócio",
          "Textos pensados para vender",
          "Perfeito no telemóvel",
          "Botão de WhatsApp",
          "SEO base para aparecer no Google",
          "Alojamento, domínio e SSL",
          "Backups e atualizações de segurança",
          "Pequenas alterações e suporte",
        ],
        pricingFootnote: "A mensalidade mantém o site online: se cancelares, o site fica offline.",
        bottomNote: "A tua pré-visualização só é publicada depois de aprovares.",
      };

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    track("chat_started");

    // Coming back from Stripe Checkout: skip the interview entirely and
    // resume straight into the "done" screen using what we stashed before
    // the redirect (React state doesn't survive a full-page navigation).
    const paid = new URLSearchParams(window.location.search).get("paid");
    if (paid !== null) {
      const tid = localStorage.getItem("sw_thread_id");
      const storedPreview = localStorage.getItem("sw_preview_url");
      const storedMarket = localStorage.getItem("sw_market") || "pt";
      marketRef.current = storedMarket;
      setMarket(storedMarket);
      threadRef.current = tid;
      setPreviewUrl(storedPreview);
      setDone(true);
      if (paid === "1") {
        track("payment_success", { market: storedMarket });
        if (tid) {
          setConfirmingPayment(true);
          pollCheckoutStatus(tid);
        } else {
          // Paid, but this browser lost track of which conversation it was
          // (storage cleared, different device) — never claim it was cancelled.
          setError(
            "O teu pagamento foi confirmado, mas perdemos a ligação a esta conversa aqui no navegador. " +
              "Fala connosco pelo WhatsApp com o comprovativo e resolvemos já."
          );
        }
      } else {
        track("payment_cancelled", { market: storedMarket });
        setPaymentCancelled(true);
        // The "Aprovar e publicar" button only opens the confirmation popup
        // when `summary` is set (see its render below) — but `summary` lives
        // in React state, which this full-page redirect back from Stripe
        // just wiped, and localStorage never stashed it (only
        // thread_id/preview_url/market). Without this, the button looked
        // like it did nothing: it set showCheckoutConfirm, but the popup's
        // own `summary &&` guard kept it from ever rendering. Refetch it so
        // trying again actually works.
        refetchSummary(tid);
      }
      return;
    }

    resolveMarket().then((m) => {
      marketRef.current = m;
      setMarket(m);
      sendTurn("");
    });
  }, []);

  function refetchSummary(tid) {
    if (!tid) return;
    fetch(`${API}/checkout-summary?thread_id=${encodeURIComponent(tid)}`)
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (data) setSummary(data);
      })
      .catch(() => {});
  }

  // Going to Stripe Checkout is a full-page navigation (`window.location.href`
  // in confirmCheckout below) — coming back via Stripe's OWN "<- Voltar"
  // link is a fresh load of our success_url (?paid=0/1, handled above). But
  // coming back via the BROWSER's own Back button instead often restores
  // the page from bfcache: the exact React state frozen the instant before
  // the redirect (publishing=true, button stuck on "A preparar o teu
  // pagamento...", disabled) with no re-run of the mount effect above and
  // no ?paid= in the URL, so none of that logic fires. `pageshow` with
  // `event.persisted` is the one reliable signal a bfcache restore
  // happened — reset to the same place a cancelled Stripe redirect lands
  // on, and refetch `summary` too, since this frozen snapshot may equally
  // be missing it.
  useEffect(() => {
    function onPageShow(e) {
      if (!e.persisted) return;
      setPublishing(false);
      setShowCheckoutConfirm(false);
      setConfirmingPayment(false);
      refetchSummary(threadRef.current);
    }
    window.addEventListener("pageshow", onPageShow);
    return () => window.removeEventListener("pageshow", onPageShow);
  }, []);

  // The webhook that actually publishes runs async on Stripe's side, so the
  // redirect back (?paid=1) can land before it's done — poll briefly for it.
  async function pollCheckoutStatus(tid, attempt = 0) {
    try {
      const res = await fetch(`${API}/checkout-status?thread_id=${encodeURIComponent(tid)}`);
      const data = await res.json();
      if (data.published_url) {
        setPublishedUrl(data.published_url);
        setConfirmingPayment(false);
        return;
      }
    } catch {}
    if (attempt < 15) {
      setTimeout(() => pollCheckoutStatus(tid, attempt + 1), 2000);
    } else {
      setConfirmingPayment(false);
      setError("O pagamento foi recebido, mas a publicação está a demorar. Atualiza a página daqui a pouco.");
    }
  }

  useEffect(() => {
    setPhoneCode(market === "br" ? "+55" : "+351");
  }, [market]);

  useEffect(() => {
    // Scroll only the chat's own message list, never the page — scrollIntoView
    // would also drag the whole page down to follow it.
    const el = msgsRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages, loading]);

  // Two free-tier services can be asleep at once: Render (backend, sleeps
  // after ~15 min idle) and Neon (the Postgres checkpointer, suspends its
  // own compute separately). A GitHub Actions cron now pings /health every
  // ~10 min to keep both warm (.github/workflows/keepalive.yml) so this
  // should be rare — but GitHub's scheduler can slip under load, so this
  // stays as the safety net: retry with backoff for up to ~90s covers even
  // a double cold start, instead of leaving the visitor on a bare
  // "failed to fetch" after a few seconds.
  const WAKE_RETRY_DELAYS_MS = [3000, 6000, 10000, 15000, 20000, 25000];

  async function sendTurn(text, attempt = 0, displayText = undefined) {
    setLoading(true);
    setError(null);
    if (attempt === 0) setWaking(false);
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
        ...(text ? [{ who: "user", text: displayText ?? text }] : []),
        { who: "bot", text: data.reply },
      ]);
      setField(data.field);
      setOptions(data.options || []);
      setOtherMode(false);
      if (data.summary) setSummary(data.summary);
      if (data.done) {
        setDone(true);
        setPreviewUrl(data.preview_url);
        // Stripe Checkout is a full-page redirect — React state is gone when the
        // client comes back, so stash what we need to resume right here.
        try {
          localStorage.setItem("sw_thread_id", threadRef.current);
          localStorage.setItem("sw_preview_url", data.preview_url);
          localStorage.setItem("sw_market", marketRef.current);
        } catch {}
      }
      setLoading(false);
      setWaking(false);
      setPreparing(false);
      setCheckingDomain(false);
      lastFailedTurnRef.current = null;
    } catch (e) {
      if (isFirstCall && attempt < WAKE_RETRY_DELAYS_MS.length) {
        if (attempt >= 1) setWaking(true); // 2nd+ miss: probably a real cold start, say so
        setTimeout(() => sendTurn(text, attempt + 1, displayText), WAKE_RETRY_DELAYS_MS[attempt]);
        return; // keep "loading" on — still trying, not a final failure yet
      }
      lastFailedTurnRef.current = isFirstCall ? { text, displayText } : null;
      setError(isFirstCall ? copy.wakeFailed : e.message);
      setLoading(false);
      setWaking(false);
      setPreparing(false);
      setCheckingDomain(false);
    }
  }

  function handleSend() {
    const text = input.trim();
    if (!text || loading || done) return;
    setInput("");
    setCheckingDomain(field === "domain");
    setPreparing(field === "domain");
    sendTurn(text);
  }

  function handleOptionClick(index) {
    if (loading || done) return;
    const label = options[index];
    track("chat_option_click", { field, market });
    setOptions([]);
    // Picking an offered domain (available, or an alternative) re-verifies
    // fast then usually goes straight into writing the site — "a escrever"
    // is the wrong label for that long tail, so show the site-prep one.
    if (field === "domain") setPreparing(true);
    sendTurn(String(index + 1), 0, label);
  }

  function handleSendPhone() {
    const digits = phoneNumber.replace(/\D/g, "");
    if (digits.length < 6 || loading || done) return;
    const text = `${phoneCode} ${phoneNumber}`.trim();
    setPhoneNumber("");
    sendTurn(text);
  }

  function handleConfirmColors() {
    if (loading || done) return;
    sendTurn(`${color1}, ${color2}`);
  }

  async function handleUploadLogo() {
    if (!logoFile || loading || uploadingLogo || !threadRef.current) return;
    setUploadingLogo(true);
    setError(null);
    try {
      const form = new FormData();
      form.append("thread_id", threadRef.current);
      form.append("file", logoFile);
      const res = await fetch(`${API}/upload-logo`, { method: "POST", body: form });
      if (!res.ok) {
        const data = await res.json().catch(() => null);
        throw new Error((data && data.detail) || copy.logoError);
      }
      setLogoFile(null);
      setUploadingLogo(false);
      sendTurn(copy.logoSentMsg);
    } catch (e) {
      setError(e.message);
      setUploadingLogo(false);
    }
  }

  function handlePhotoFilesChange(e) {
    setPhotoFiles(Array.from(e.target.files || []).slice(0, 3));
  }

  async function handleUploadPhotos() {
    if (!photoFiles.length || loading || uploadingPhotos || !threadRef.current) return;
    setUploadingPhotos(true);
    setError(null);
    try {
      const form = new FormData();
      form.append("thread_id", threadRef.current);
      photoFiles.forEach((f) => form.append("files", f));
      const res = await fetch(`${API}/upload-photos`, { method: "POST", body: form });
      if (!res.ok) {
        const data = await res.json().catch(() => null);
        throw new Error((data && data.detail) || copy.photosError);
      }
      setPhotoFiles([]);
      setUploadingPhotos(false);
      sendTurn(copy.photosSentMsg);
    } catch (e) {
      setError(e.message);
      setUploadingPhotos(false);
    }
  }

  async function confirmCheckout() {
    track("checkout_confirmed", { market });
    setShowCheckoutConfirm(false);
    setPublishing(true);
    setError(null);
    setPaymentCancelled(false);
    try {
      const res = await fetch(`${API}/create-checkout`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ thread_id: threadRef.current }),
      });
      if (!res.ok) throw new Error(copy.checkoutError);
      const data = await res.json();
      window.location.href = data.checkout_url; // full redirect to Stripe's hosted page
    } catch (e) {
      setError(e.message);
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
          <a className="btn btn-primary" href={copy.backHref}>
            {copy.back}
          </a>
        </div>
      </header>

      <section className="chathero">
        <div className="wrap grid">
          <div>
            <span className="eyebrow">{copy.heroEyebrow}</span>
            <h1>
              {copy.heroTitleLead} <span className="hl">{copy.heroTitleHl}</span> {copy.heroTitleTail}
            </h1>
            <p className="lead">{copy.heroLead}</p>
            <div className="pts">
              <span>
                <i className="dot">1</i> {copy.pt1}
              </span>
              <span>
                <i className="dot">2</i> {copy.pt2}
              </span>
              <span>
                <i className="dot">3</i> {copy.pt3}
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
                <div className="msg bot typing">
                  {waking
                    ? copy.typingWaking
                    : checkingDomain
                    ? copy.typingDomain
                    : preparing
                    ? copy.typingPreparing
                    : copy.typingWriting}
                </div>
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
                      {copy.useColors}
                    </button>
                  </div>
                )}
                {field === "logo" && (
                  <div className="color-picker-row">
                    <label className="color-field" style={{ flex: 1 }}>
                      <span>{copy.logoLabel}</span>
                      <input
                        type="file"
                        accept="image/png,image/jpeg,image/webp"
                        onChange={(e) => setLogoFile(e.target.files?.[0] || null)}
                        disabled={uploadingLogo}
                      />
                    </label>
                    <button
                      className="btn btn-primary color-confirm"
                      onClick={handleUploadLogo}
                      disabled={!logoFile || loading || uploadingLogo}
                    >
                      {uploadingLogo ? copy.sendingLogo : copy.sendLogo}
                    </button>
                  </div>
                )}
                {field === "photos" && (
                  <div className="color-picker-row">
                    <label className="color-field" style={{ flex: 1 }}>
                      <span>{copy.photosLabel}</span>
                      <input
                        type="file"
                        accept="image/png,image/jpeg,image/webp"
                        multiple
                        onChange={handlePhotoFilesChange}
                        disabled={uploadingPhotos}
                      />
                    </label>
                    <button
                      className="btn btn-primary color-confirm"
                      onClick={handleUploadPhotos}
                      disabled={!photoFiles.length || loading || uploadingPhotos}
                    >
                      {uploadingPhotos ? copy.sendingPhotos : copy.sendPhotos}
                    </button>
                  </div>
                )}
                {field === "business_type" && (
                  <div className="field-select-row">
                    <select
                      className="field-select"
                      disabled={loading}
                      value={otherMode ? "__other__" : ""}
                      onChange={(e) => {
                        if (e.target.value === "__other__") {
                          setOtherMode(true);
                          return;
                        }
                        handleOptionClick(Number(e.target.value));
                      }}
                    >
                      <option value="" disabled>
                        {copy.selectPlaceholder}
                      </option>
                      {options.map((opt, i) => (
                        <option key={i} value={i}>
                          {opt}
                        </option>
                      ))}
                      <option value="__other__">{copy.otherOption}</option>
                    </select>
                  </div>
                )}
                {(field === "pages" ||
                  field === "has_content" ||
                  field === "has_photos" ||
                  field === "wants_whatsapp" ||
                  (field === "domain" && options.length > 0)) && (
                  <div className="option-radios">
                    {options.map((opt, i) => (
                      <label key={i} className="radio-option">
                        <input
                          type="radio"
                          name="field-choice"
                          disabled={loading}
                          onChange={() => handleOptionClick(i)}
                        />
                        <span>{opt}</span>
                      </label>
                    ))}
                    {field === "pages" && (
                      <label className="radio-option">
                        <input
                          type="radio"
                          name="field-choice"
                          disabled={loading}
                          checked={otherMode}
                          onChange={() => setOtherMode(true)}
                        />
                        <span>{copy.otherOption}</span>
                      </label>
                    )}
                  </div>
                )}
                {field === "phone" ? (
                  <div className="chat-input phone-row">
                    <select
                      className="phone-code"
                      value={phoneCode}
                      onChange={(e) => setPhoneCode(e.target.value)}
                      disabled={loading}
                    >
                      <option value="+351">🇵🇹 +351</option>
                      <option value="+55">🇧🇷 +55</option>
                      <option value="+34">🇪🇸 +34</option>
                      <option value="+33">🇫🇷 +33</option>
                      <option value="+44">🇬🇧 +44</option>
                      <option value="+1">🇺🇸 +1</option>
                    </select>
                    <input
                      type="tel"
                      value={phoneNumber}
                      onChange={(e) => setPhoneNumber(e.target.value)}
                      onKeyDown={(e) => e.key === "Enter" && handleSendPhone()}
                      placeholder={copy.phonePlaceholder}
                      aria-label={copy.inputAriaLabel}
                      disabled={loading}
                      autoComplete="off"
                    />
                    <button
                      onClick={handleSendPhone}
                      disabled={loading || phoneNumber.replace(/\D/g, "").length < 6}
                    >
                      {copy.send}
                    </button>
                  </div>
                ) : (
                  ["name", "services", "domain", "email", "logo", "photos"].includes(field) ||
                  (otherMode && (field === "business_type" || field === "pages")) ? (
                    <div className="chat-input">
                      <input
                        value={input}
                        onChange={(e) => setInput(e.target.value)}
                        onKeyDown={(e) => e.key === "Enter" && handleSend()}
                        placeholder={
                          field === "colors"
                            ? copy.colorsPlaceholder
                            : field === "logo"
                            ? copy.logoPlaceholder
                            : field === "photos"
                            ? copy.photosPlaceholder
                            : copy.inputPlaceholder
                        }
                        aria-label={copy.inputAriaLabel}
                        disabled={loading}
                        autoComplete="off"
                      />
                      <button onClick={handleSend} disabled={loading || !input.trim()}>
                        {copy.send}
                      </button>
                    </div>
                  ) : null
                )}
              </>
            ) : (
              <div className="chat-done">
                {previewUrl && (
                  <a className="btn btn-ghost-chat" href={previewUrl} target="_blank" rel="noopener noreferrer">
                    {copy.viewPreview}
                  </a>
                )}
                {/* Both markets now have a real checkout (Stripe handles BRL
                    directly for BR, no Pagar.me needed) — the WhatsApp
                    handoff button stays retired once end-to-end works. */}
                {confirmingPayment ? (
                  <p className="edit-note">{copy.confirmingPayment}</p>
                ) : publishedUrl ? (
                  <>
                    <a className="btn btn-primary" href={publishedUrl} target="_blank" rel="noopener noreferrer">
                      {copy.viewPublished}
                    </a>
                    <p className="edit-note">{copy.publishedNote}</p>
                  </>
                ) : (
                  <>
                    <button
                      className="btn btn-primary"
                      onClick={() => {
                        track("checkout_opened", { market });
                        setShowCheckoutConfirm(true);
                      }}
                      disabled={publishing}
                    >
                      {publishing ? copy.preparingPayment : copy.publish}
                    </button>
                    {paymentCancelled && <p className="edit-note">{copy.paymentCancelled}</p>}
                  </>
                )}
              </div>
            )}
          </div>
        </div>
      </section>

      {error && (
        <p className="chat-error">
          {error}
          {lastFailedTurnRef.current && (
            <button
              type="button"
              className="btn btn-retry"
              onClick={() => {
                const { text, displayText } = lastFailedTurnRef.current;
                sendTurn(text, 0, displayText);
              }}
            >
              {copy.retryButton}
            </button>
          )}
        </p>
      )}

      <section className="pricing">
        <div className="wrap">
          <div className="pcard">
            <span className="eyebrow">{copy.pricingEyebrow}</span>
            <div className="price">
              {copy.price}
              {copy.priceNote && <span className="price-note"> ({copy.priceNote})</span>}
            </div>
            <div className="permo">{copy.permoHtml}</div>
            <ul className="incl">
              {copy.incl.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
            <p className="permo" style={{ marginTop: "1.4rem", fontSize: ".85rem" }}>
              {copy.pricingFootnote}
            </p>
          </div>
        </div>
      </section>

      <div className="note">{copy.bottomNote}</div>

      {showCheckoutConfirm && summary && (
        <div className="modal-backdrop" onClick={() => setShowCheckoutConfirm(false)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <h3>{copy.confirmTitle}</h3>
            <dl className="modal-summary-list">
              <dt>{copy.confirmBusiness}</dt>
              <dd>
                {summary.name} · {summary.business_type}
              </dd>
              <dt>{copy.confirmDomain}</dt>
              <dd>
                {summary.domain ? (
                  <>
                    www.{summary.domain}
                    {summary.domain_price && (
                      <>
                        <br />
                        <span className="muted-note">{summary.domain_price}</span>
                      </>
                    )}
                  </>
                ) : (
                  copy.confirmDomainNone
                )}
              </dd>
              {summary.colors?.length > 0 && (
                <>
                  <dt>{copy.confirmColors}</dt>
                  <dd className="modal-swatches">
                    {summary.colors.map((c, i) => (
                      <span key={i} className="swatch-dot" style={{ background: c }} title={c} />
                    ))}
                  </dd>
                </>
              )}
              {summary.pages?.length > 0 && (
                <>
                  <dt>{copy.confirmPages}</dt>
                  <dd>{summary.pages.join(", ")}</dd>
                </>
              )}
            </dl>
            <div className="modal-price-row">
              <span>{copy.confirmSiteLine}</span>
              <strong>{summary.site_price}</strong>
            </div>
            {summary.domain && summary.domain_price && (
              <div className="modal-price-row">
                <span>{copy.confirmDomainLine}</span>
                <strong>{summary.domain_price}</strong>
              </div>
            )}
            <div className="modal-price-row modal-price-total">
              <span>{copy.confirmTotal}</span>
              <strong>{summary.total_price}</strong>
            </div>
            <p className="modal-note">{copy.confirmMonthlyNote(summary.monthly_price)}</p>
            <div className="modal-actions">
              <button className="btn btn-ghost-chat" onClick={() => setShowCheckoutConfirm(false)}>
                {copy.confirmCancel}
              </button>
              <button className="btn btn-primary" onClick={confirmCheckout} disabled={publishing}>
                {publishing ? copy.preparingPayment : copy.confirmButton}
              </button>
            </div>
          </div>
        </div>
      )}

      <footer>SenneWeb AI · {new Date().getFullYear()}</footer>
    </>
  );
}
