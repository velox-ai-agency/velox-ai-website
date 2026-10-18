const HeroSection = () => {
  return (
    <section className="relative min-h-screen flex items-center justify-center overflow-hidden px-4 pt-24 pb-20">
      {/* Background Gradient Orbs */}
      <div className="absolute top-32 right-32 w-[500px] h-[500px] bg-primary/15 rounded-full blur-[120px]"></div>
      <div className="absolute bottom-32 left-32 w-[400px] h-[400px] bg-gold-500/10 rounded-full blur-[100px]"></div>
      <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[700px] h-[700px] bg-primary/5 rounded-full blur-[150px]"></div>
      
      {/* Grid Pattern */}
      <div className="absolute inset-0 opacity-[0.03]" style={{
        backgroundImage: `linear-gradient(rgba(212, 168, 83, 0.5) 1px, transparent 1px), linear-gradient(90deg, rgba(212, 168, 83, 0.5) 1px, transparent 1px)`,
        backgroundSize: '60px 60px'
      }}></div>

      <div className="relative z-10 text-center max-w-5xl mx-auto">
        {/* Badge */}
        <div className="inline-flex items-center gap-2 px-5 py-2.5 rounded-full bg-primary/10 border border-primary/30 mb-8">
          <span className="w-2 h-2 bg-green-400 rounded-full animate-pulse"></span>
          <span className="text-sm text-primary-light font-medium">متاحين الآن — بنرد على استفساراتك 24/7</span>
        </div>

        {/* Main Heading */}
        <h1 className="text-4xl md:text-6xl lg:text-7xl font-black mb-6 leading-tight">
          <span className="gradient-text">Velox AI</span>
          <br />
          <span className="text-white">موظفك الذكي اللي بيشتغل</span>
          <br />
          <span className="text-white">
            <span className="inline-block gradient-text">24/7</span> — من غير إجازة
          </span>
        </h1>

        {/* Subtitle */}
        <p className="text-lg md:text-xl lg:text-2xl text-gray-300 mb-10 max-w-3xl mx-auto leading-relaxed">
          شات بوت ذكي بيرد على عملاءك على <span className="text-primary-light font-semibold">WhatsApp</span> و <span className="text-primary-light font-semibold">Telegram</span> — بياخد الطلبات، بيحجز المواعيد، وبيجيب لـ leads ويوديها لـ CRM أوتوماتيك
        </p>

        {/* CTA Buttons */}
        <div className="flex flex-col sm:flex-row gap-4 justify-center items-center">
          <a
            href="#pricing"
            className="group relative px-8 py-4 btn-primary rounded-xl text-dark font-bold text-lg"
          >
            <span className="relative z-10 flex items-center gap-2">
              ابدأ تجربة مجانية
              <svg className="w-5 h-5 rotate-180 group-hover:-translate-x-1 transition-transform" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M17 8l4 4m0 0l-4 4m4-4H3" />
              </svg>
            </span>
          </a>
          <a
            href="#features"
            className="px-8 py-4 btn-secondary rounded-xl text-primary-light font-bold text-lg"
          >
            شوف المميزات
          </a>
        </div>

        {/* Stats */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-6 mt-20 max-w-4xl mx-auto">
          <div className="glass-card rounded-2xl p-6 text-center group hover:border-primary/40 transition-all">
            <div className="text-3xl md:text-4xl font-black gradient-text">+500</div>
            <div className="text-sm text-gray-400 mt-2">شركة بتستخدم Velox</div>
          </div>
          <div className="glass-card rounded-2xl p-6 text-center group hover:border-primary/40 transition-all">
            <div className="text-3xl md:text-4xl font-black gradient-text">1M+</div>
            <div className="text-sm text-gray-400 mt-2">رسالة شهرياً</div>
          </div>
          <div className="glass-card rounded-2xl p-6 text-center group hover:border-primary/40 transition-all">
            <div className="text-3xl md:text-4xl font-black gradient-text">99.9%</div>
            <div className="text-sm text-gray-400 mt-2">وقت التشغيل</div>
          </div>
          <div className="glass-card rounded-2xl p-6 text-center group hover:border-primary/40 transition-all">
            <div className="text-3xl md:text-4xl font-black gradient-text">+50K</div>
            <div className="text-sm text-gray-400 mt-2">عميل سعيد</div>
          </div>
        </div>

        {/* Trust Badges */}
        <div className="mt-12 flex items-center justify-center gap-6 flex-wrap">
          <div className="flex items-center gap-2 text-gray-500 text-sm">
            <svg className="w-4 h-4 text-green-400" fill="currentColor" viewBox="0 0 20 20">
              <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z" clipRule="evenodd" />
            </svg>
            <span>بدون بطاقة ائتمان</span>
          </div>
          <div className="flex items-center gap-2 text-gray-500 text-sm">
            <svg className="w-4 h-4 text-green-400" fill="currentColor" viewBox="0 0 20 20">
              <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z" clipRule="evenodd" />
            </svg>
            <span>ضمان استرداد 14 يوم</span>
          </div>
          <div className="flex items-center gap-2 text-gray-500 text-sm">
            <svg className="w-4 h-4 text-green-400" fill="currentColor" viewBox="0 0 20 20">
              <path fillRule="evenodd" d="M10 18a8 8 0 100-16 8 8 0 000 16zm3.707-9.293a1 1 0 00-1.414-1.414L9 10.586 7.707 9.293a1 1 0 00-1.414 1.414l2 2a1 1 0 001.414 0l4-4z" clipRule="evenodd" />
            </svg>
            <span>دعم 24/7</span>
          </div>
        </div>
      </div>

      {/* Scroll Indicator */}
      <div className="absolute bottom-8 left-1/2 -translate-x-1/2 animate-bounce">
        <a href="#features" className="flex items-center gap-2 text-gray-500 hover:text-primary-light transition-colors">
          <span className="text-sm">اكتشف المزيد</span>
          <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 14l-7 7m0 0l-7-7m7 7V3" />
          </svg>
        </a>
      </div>
    </section>
  )
}

export default HeroSection
