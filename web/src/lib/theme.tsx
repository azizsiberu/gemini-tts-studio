import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

type ThemeChoice = "light" | "dark";

type ThemeValue = {
  choice: ThemeChoice;
  dark: boolean;
  setChoice: (choice: ThemeChoice) => void;
  toggle: () => void;
};

const ThemeContext = createContext<ThemeValue | null>(null);

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [choice, setChoiceState] = useState<ThemeChoice>(() => {
    const stored = localStorage.getItem("theme");
    if (stored === "light" || stored === "dark") return stored;
    return "dark";
  });

  const dark = choice === "dark";

  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    localStorage.setItem("theme", choice);
  }, [choice, dark]);

  const value = useMemo<ThemeValue>(
    () => ({
      choice,
      dark,
      setChoice: setChoiceState,
      toggle: () => setChoiceState(dark ? "light" : "dark"),
    }),
    [choice, dark],
  );

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme() {
  const value = useContext(ThemeContext);
  if (!value) throw new Error("ThemeProvider missing");
  return value;
}
