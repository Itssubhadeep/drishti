import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { HashRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppProvider } from "./components/ui.jsx";
import { CaseLayout } from "./components/Layout.jsx";
import Cases from "./pages/Cases.jsx";
import Overview from "./pages/Overview.jsx";
import Review from "./pages/Review.jsx";
import Narratives from "./pages/Narratives.jsx";
import Evidence from "./pages/Evidence.jsx";
import Report from "./pages/Report.jsx";
import "./styles.css";

// Hash routing (#/case/...) keeps every screen working when the backend serves the built files at /ui.
createRoot(document.getElementById("root")).render(
  <StrictMode>
    <AppProvider>
      <HashRouter>
        <Routes>
          <Route path="/" element={<Cases />} />
          <Route path="/case/:cid" element={<CaseLayout />}>
            <Route index element={<Navigate to="overview" replace />} />
            <Route path="overview" element={<Overview />} />
            <Route path="review" element={<Review />} />
            <Route path="narratives" element={<Narratives />} />
            <Route path="evidence" element={<Evidence />} />
            <Route path="report" element={<Report />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </HashRouter>
    </AppProvider>
  </StrictMode>,
);
