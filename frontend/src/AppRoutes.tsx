import { Navigate, Route, Routes } from 'react-router'
import { RequireSession } from './auth/RequireSession'
import { AppShell } from './layout/AppShell'
import { ActivityPage } from './pages/ActivityPage'
import { CalendarPage } from './pages/CalendarPage'
import { LoginPage } from './pages/LoginPage'
import { PlannedSessionPage } from './pages/PlannedSessionPage'
import { PlanningPage } from './pages/PlanningPage'
import { RaceDayPage } from './pages/RaceDayPage'
import { SettingsPage } from './pages/SettingsPage'
import { StatisticsPage } from './pages/StatisticsPage'

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<RequireSession />}>
        <Route element={<AppShell />}>
          <Route path="/calendar" element={<CalendarPage />} />
          <Route path="/calendar/activity/:id" element={<ActivityPage />} />
          <Route
            path="/calendar/planned/:id"
            element={<PlannedSessionPage />}
          />
          <Route path="/calendar/event/:id" element={<RaceDayPage />} />
          <Route path="/planning" element={<PlanningPage />} />
          <Route path="/statistics" element={<StatisticsPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="*" element={<Navigate to="/calendar" replace />} />
        </Route>
      </Route>
    </Routes>
  )
}
