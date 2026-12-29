export default function Home() {
  return (
    <>
      <header>
        <div className="wrap nav">
          <div className="brand">
            <span className="mark">S</span>SenneWeb AI
          </div>
          <a className="btn btn-primary" href="/chat">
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
          <a className="btn btn-primary" href="/chat">
            Criar o meu site
          </a>
        </div>
      </section>

      <footer>SenneWeb AI · {new Date().getFullYear()}</footer>
    </>
  );
}
