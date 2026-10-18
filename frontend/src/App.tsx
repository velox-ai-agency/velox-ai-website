import { Routes, Route } from 'react-router-dom'
import Navbar from './components/Navbar'
import HeroSection from './components/HeroSection'
import FeaturesGrid from './components/FeaturesGrid'
import HowItWorks from './components/HowItWorks'
import PricingSection from './components/PricingSection'
import TestimonialsSection from './components/TestimonialsSection'
import CTASection from './components/CTASection'
import Footer from './components/Footer'
import ChatWidget from './components/ChatWidget'
import BlogPage from './pages/BlogPage'
import BlogPostPage from './pages/BlogPostPage'

function LandingPage() {
  return (
    <>
      <HeroSection />
      <FeaturesGrid />
      <HowItWorks />
      <PricingSection />
      <TestimonialsSection />
      <CTASection />
    </>
  )
}

function App() {
  return (
    <div className="min-h-screen bg-dark">
      <Navbar />
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/blog" element={<BlogPage />} />
        <Route path="/blog/:slug" element={<BlogPostPage />} />
      </Routes>
      <Footer />
      <ChatWidget />
    </div>
  )
}

export default App
