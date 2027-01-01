import { Component, type ErrorInfo, type ReactNode } from "react";

/** Filet de sécurité : une erreur d'affichage sur un écran ne doit pas faire disparaître toute l'application. */
export default class ErreurEcran extends Component<{ children: ReactNode }, { erreur: boolean }> {
  state = { erreur: false };

  static getDerivedStateFromError() {
    return { erreur: true };
  }

  componentDidCatch(erreur: Error, info: ErrorInfo) {
    console.error("Erreur d'affichage", erreur, info.componentStack);
  }

  render() {
    if (!this.state.erreur) return this.props.children;
    return (
      <div className="carte carte-alerte" role="alert">
        <h2>Cet écran n'a pas pu s'afficher</h2>
        <p>Rien n'est perdu : vos données sont intactes. Rechargez la page ; si le problème revient, prévenez-moi.</p>
        <button onClick={() => window.location.reload()}>Recharger la page</button>
      </div>
    );
  }
}
