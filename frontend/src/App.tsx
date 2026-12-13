import { lazy, Suspense } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import ChatPage from './chat/ChatPage'
import { AuthProvider, RequireAuth } from './admin/auth'

const AdminLayout = lazy(() => import('./admin/AdminLayout'))
const LoginPage = lazy(() => import('./admin/LoginPage'))
const OverviewPage = lazy(() => import('./admin/OverviewPage'))
const DocumentsPage = lazy(() => import('./admin/DocumentsPage'))
const DocumentDetailPage = lazy(() => import('./admin/DocumentDetailPage'))
const ImportPage = lazy(() => import('./admin/ImportPage'))
const SourcesPage = lazy(() => import('./admin/SourcesPage'))
const IndexingPage = lazy(() => import('./admin/IndexingPage'))
const ReportsPage = lazy(() => import('./admin/ReportsPage'))
const AuditPage = lazy(() => import('./admin/AuditPage'))
const UsersPage = lazy(() => import('./admin/UsersPage'))

const Loading = () => <div className="grid h-full place-items-center text-[13px] text-muted">Loading…</div>

export default function App() {
  return (
    <BrowserRouter>
      <Suspense fallback={<Loading />}>
        <Routes>
          <Route path="/" element={<ChatPage />} />
          <Route path="/admin/*" element={
            <AuthProvider>
              <Routes>
                <Route path="login" element={<LoginPage />} />
                <Route element={<RequireAuth><AdminLayout /></RequireAuth>}>
                  <Route index element={<OverviewPage />} />
                  <Route path="queue" element={<DocumentsPage queue />} />
                  <Route path="documents" element={<DocumentsPage />} />
                  <Route path="documents/:id" element={<DocumentDetailPage />} />
                  <Route path="import" element={<ImportPage />} />
                  <Route path="sources" element={<SourcesPage />} />
                  <Route path="indexing" element={<IndexingPage />} />
                  <Route path="reports" element={<ReportsPage />} />
                  <Route path="audit" element={<AuditPage />} />
                  <Route path="users" element={<UsersPage />} />
                </Route>
                <Route path="*" element={<Navigate to="/admin" replace />} />
              </Routes>
            </AuthProvider>} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
    </BrowserRouter>)
}
