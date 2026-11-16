import { Navigate, Route, Routes } from "react-router-dom";
import Sidebar from "./components/layout/Sidebar";
import ChatPage from "./pages/ChatPage";
import ToolSelectPage from "./pages/ToolSelectPage";
import WorkspacePage from "./pages/WorkspacePage";
import AgentPage from "./pages/AgentPage";
import HitlPage from "./pages/HitlPage";
import RuntimePage from "./pages/RuntimePage";
import DashboardPage from "./pages/DashboardPage";
import FeedbackPage from "./pages/FeedbackPage";
import KnowledgePage from "./pages/KnowledgePage";
import McpPackagesPage from "./pages/McpPackagesPage";

export default function App() {
  return (
    <div className="flex h-screen w-screen overflow-hidden bg-slate-50">
      <Sidebar />
      <main className="min-w-0 flex-1">
        <Routes>
          <Route path="/" element={<Navigate to="/chat" replace />} />
          <Route path="/chat" element={<ChatPage />} />
          <Route path="/tools" element={<ToolSelectPage />} />
          <Route path="/workspace" element={<WorkspacePage />} />
          <Route path="/agents" element={<AgentPage />} />
          <Route path="/mcp-packages" element={<McpPackagesPage />} />
          <Route path="/hitl" element={<HitlPage />} />
          <Route path="/runtime" element={<RuntimePage />} />
          <Route path="/dashboard" element={<DashboardPage />} />
          <Route path="/knowledge" element={<KnowledgePage />} />
          <Route path="/feedback" element={<FeedbackPage />} />
          {/* 이름 변경 전 경로 — 북마크가 깨지지 않게 넘겨준다 */}
          <Route path="/quality" element={<Navigate to="/feedback" replace />} />
        </Routes>
      </main>
    </div>
  );
}
