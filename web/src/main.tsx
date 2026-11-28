import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource/geist/400.css";
import "@fontsource/geist/500.css";
import "@fontsource/geist/600.css";
import "@fontsource/geist-mono/400.css";
import "@fontsource/instrument-serif/400.css";
import "@fontsource/instrument-serif/400-italic.css";
import "./tokens.css";
import "./index.css";
import { ThemeProvider } from "./lib/theme";
import { Header } from "./components/Header";
import { Studio } from "./pages/Studio";
import { Admin } from "./pages/Admin";
import { Docs } from "./pages/Docs";

function App() {
  const [path, setPath] = useState(window.location.pathname);

  useEffect(() => {
    const onPop = () => setPath(window.location.pathname);
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  function go(href: string) {
    window.history.pushState({}, "", href);
    setPath(href);
  }

  const page = path.startsWith("/admin") ? "admin" : path.startsWith("/docs") ? "docs" : "studio";

  return (
    <ThemeProvider>
      <div className="min-h-screen bg-bg text-ink">
        <Header path={page} go={go} />
        {page === "admin" ? <Admin /> : page === "docs" ? <Docs /> : <Studio />}
      </div>
    </ThemeProvider>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
