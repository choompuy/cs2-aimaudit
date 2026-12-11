import React from "react";
import ReactDOM from "react-dom/client";
import "./styles/index.css";

function Bootstrap() {
  return <main className="app-shell"><h1>CS2 AimAudit</h1><p>Web client scaffold — migration in progress.</p></main>;
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode><Bootstrap /></React.StrictMode>,
);
