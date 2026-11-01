import { BrowserRouter, Route, Routes } from "react-router-dom";
import AppLayout from "./layouts/AppLayout";
import Dashboard from "./pages/Dashboard";
import Datasets from "./pages/Datasets";
import GeneExplorer from "./pages/GeneExplorer";
import Histopathology from "./pages/Histopathology";
import ModelPerformance from "./pages/ModelPerformance";
import Multimodal from "./pages/Multimodal";
import Reports from "./pages/Reports";
import Settings from "./pages/Settings";
import Spatial from "./pages/Spatial";
import TumourSpot from "./pages/TumourSpot";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<AppLayout />}>
          <Route index element={<Dashboard />} />
          <Route path="tumourspot" element={<TumourSpot />} />
          <Route path="spatial" element={<Spatial />} />
          <Route path="histopathology" element={<Histopathology />} />
          <Route path="multimodal" element={<Multimodal />} />
          <Route path="genes" element={<GeneExplorer />} />
          <Route path="models" element={<ModelPerformance />} />
          <Route path="reports" element={<Reports />} />
          <Route path="datasets" element={<Datasets />} />
          <Route path="settings" element={<Settings />} />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
