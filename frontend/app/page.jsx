export default function Home() {
  return (
    <>
      <header>
        <div className="wrap nav">
          <div className="brand">
            <span className="mark">S</span>SenneWeb AI
          </div>
          <a className="btn btn-primary" href="#comecar">
            Começar
          </a>
        </div>
      </header>

      <section className="hero">
        <div className="wrap">
          <span className="eyebrow">Sites profissionais com IA</span>
          <h1>
            O seu site, <span className="hl">feito a conversar</span>.
          </h1>
          <p className="lead">
            Responda a algumas perguntas ao nosso assistente, veja uma
            pré-visualização real do seu site e publique quando aprovar.
          </p>
          <a className="btn btn-primary" href="#comecar">
            Criar o meu site
          </a>
        </div>
      </section>

      <section id="comecar" style={{ padding: "1rem 0 4rem" }}>
        <div className="wrap">
          <div className="soon">
            <h2>Assistente em construção 🚧</h2>
            <p>
              Aqui vai entrar o chat com o agente (backend FastAPI + LangGraph) e
              a pré-visualização ao vivo do site. É por aqui que vamos trabalhar a
              partir de amanhã.
            </p>
          </div>
        </div>
      </section>

      <footer>SenneWeb AI · {new Date().getFullYear()}</footer>
    </>
  );
}
