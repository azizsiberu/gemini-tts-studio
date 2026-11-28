import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource/geist/400.css";
import "@fontsource/geist/500.css";
import "@fontsource/geist/600.css";
import "@fontsource/geist-mono/400.css";
import "./tokens.css";
import "./index.css";
import { AuthProvider, useAuth } from "./lib/auth";
import { ThemeProvider } from "./lib/theme";
import { Header } from "./components/Header";
import { Studio } from "./pages/Studio";
import { Admin } from "./pages/Admin";
import { Docs } from "./pages/Docs";
import { Account } from "./pages/Account";
import { AuthModal, AuthPage } from "./pages/Auth";

function Shell({ page, go }: { page: string; go: (href: string) => void }) {
  const { user, loading, privateMode, hasUsers } = useAuth();
  const locked = privateMode && !user && page !== "admin";

  return (
    <div className="framer-canvas min-h-screen bg-bg text-ink">
      <Header path={page} go={go} />
      {loading ? (
        <main className="mx-auto flex min-h-[calc(100vh-80px)] max-w-md items-center justify-center px-4">
          <div className="h-64 w-full animate-pulse rounded-2xl border border-line bg-surface" />
        </main>
      ) : locked ? (
        <AuthPage initialMode={hasUsers ? "login" : "register"} go={go} />
      ) : page === "admin" ? (
        <Admin />
      ) : page === "docs" ? (
        <Docs />
      ) : page === "account" ? (
        <Account go={go} />
      ) : page === "login" ? (
        <AuthPage initialMode="login" go={go} />
      ) : page === "register" ? (
        <AuthPage initialMode="register" go={go} />
      ) : (
        <Studio go={go} />
      )}
      <AuthModal />
    </div>
  );
}

function App() {
  const [path, setPath] = useState(window.location.pathname);

  useEffect(() => {
    const onPop = () => setPath(window.location.pathname);
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  function go(href: string) {
    if (href === path) return;
    window.history.pushState({}, "", href);
    setPath(href);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  const page = path.startsWith("/admin")
    ? "admin"
    : path.startsWith("/docs")
      ? "docs"
      : path.startsWith("/account")
        ? "account"
        : path.startsWith("/login")
          ? "login"
          : path.startsWith("/register")
            ? "register"
            : "studio";

  return (
    <ThemeProvider>
      <AuthProvider>
        <Shell page={page} go={go} />
      </AuthProvider>
    </ThemeProvider>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
