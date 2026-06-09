import { Header } from './components/Header'
import { WorklistTable } from './components/WorklistTable'
import { ReferralPanel } from './components/ReferralPanel'

export function App() {
  return (
    <div className="min-h-screen bg-stone-50">
      <Header />
      <main>
        <WorklistTable />
        <ReferralPanel />
      </main>
    </div>
  )
}
