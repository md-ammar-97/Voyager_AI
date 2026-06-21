import { BrowserRouter, Route, Routes } from 'react-router-dom'
import { LandingScreen } from './components/screens/LandingScreen'
import { ItineraryScreen } from './components/screens/ItineraryScreen'
import { SharedPlanScreen } from './components/screens/SharedPlanScreen'
import { SavedPlansScreen } from './components/screens/SavedPlansScreen'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<LandingScreen />} />
        <Route path="/plan/:requestId" element={<ItineraryScreen />} />
        <Route path="/share/:token" element={<SharedPlanScreen />} />
        <Route path="/itineraries" element={<SavedPlansScreen />} />
      </Routes>
    </BrowserRouter>
  )
}
