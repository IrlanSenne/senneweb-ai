# SenneWeb AI — Frontend

Next.js (App Router) app for the SenneWeb AI product: the customer chats with the
AI assistant, sees a live preview of their site, and publishes once approved.
Deploys to Vercel.

## Requisitos

- Node.js 18+ (instalar primeiro — ainda não está na máquina)

## Como arrancar

```bash
cd frontend
cp .env.local.example .env.local   # aponta para o backend FastAPI
npm install
npm run dev
```

Abre http://localhost:3000

## Estrutura

- `app/layout.jsx` — layout + fontes (Outfit + Plus Jakarta Sans)
- `app/page.jsx` — landing (placeholder do assistente)
- `app/globals.css` — tema dark da marca

## A seguir

- Chat com o agente (backend `../backend`, FastAPI + LangGraph)
- Pré-visualização ao vivo do site gerado
- Aprovação + pagamento + publicação no WordPress
