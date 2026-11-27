import { Route, Routes } from "react-router-dom";
import { AdminPage } from "./pages/Admin";
import { GuidePage } from "./pages/Guide";
import { StudioPage } from "./pages/Studio";

export function App() {
  return (
    <Routes>
      <Route path="/" element={<StudioPage />} />
      <Route path="/admin" element={<AdminPage />} />
      <Route path="/panduan" element={<GuidePage />} />
    </Routes>
  );
}
