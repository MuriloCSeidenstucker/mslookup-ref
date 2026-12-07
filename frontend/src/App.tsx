import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { CommercialKnowledgePage } from "./pages/CommercialKnowledgePage";
import { ConferenceWorkspacePage } from "./pages/ConferenceWorkspacePage";
import { HomePage } from "./pages/HomePage";
import { LookupPage } from "./pages/LookupPage";
import { NewConferencePage } from "./pages/NewConferencePage";
import { OperationalMemoryPage } from "./pages/OperationalMemoryPage";
import { ReviewExportPage } from "./pages/ReviewExportPage";

export function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<HomePage />} />
        <Route path="/conferences/new" element={<NewConferencePage />} />
        <Route path="/conferences/:conferenceId" element={<ConferenceWorkspacePage />} />
        <Route
          path="/conferences/:conferenceId/review"
          element={<ReviewExportPage />}
        />
        <Route path="/lookup" element={<LookupPage />} />
        <Route path="/commercial-knowledge" element={<CommercialKnowledgePage />} />
        <Route path="/operational-memory" element={<OperationalMemoryPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}

export default App;
