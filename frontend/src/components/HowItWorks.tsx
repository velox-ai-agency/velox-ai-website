const steps = [
  {
    number: '01',
    icon: (
      <svg className="w-10 h-10" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M18 9v3m0 0v3m0-3h3m-3 0h-3m-2-5a4 4 0 11-8 0 4 4 0 018 0zM3 20a6 6 0 0112 0v1H3v-1z" />
      </svg>
    ),
    title: 'احسابك في دقيقة',
    description: 'سجل حسابك مجاناً في Velox AI من غير ما تحتاج لبطاقة ائتمان. بتاخد دقائق بس وتقدر تبدأ فوراً.',
  },
  {
    number: '02',
    icon: (
      <svg className="w-10 h-10" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M11 4a2 2 0 114 0v1a1 1 0 001 1h3a1 1 0 011 1v3a1 1 0 01-1 1h-1a2 2 0 100 4h1a1 1 0 011 1v3a1 1 0 01-1 1h-3a1 1 0 01-1-1v-1a2 2 0 10-4 0v1a1 1 0 01-1 1H7a1 1 0 01-1-1v-3a1 1 0 00-1-1H4a2 2 0 110-4h1a1 1 0 001-1V7a1 1 0 011-1h3a1 1 0 001-1V4z" />
      </svg>
    ),
    title: 'اربط قنوات التواصل',
    description: 'اربط WhatsApp و Telegram وأي قناة تانية بضغطة زر. Velox بيدعم كل المنصات المشهورة.',
  },
  {
    number: '03',
    icon: (
      <svg className="w-10 h-10" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M13 10V3L4 14h7v7l9-11h-7z" />
      </svg>
    ),
    title: 'البوت بيشتغل لوحده',
    description: 'كل حاجة بتشتغل أوتوماتيك — الردود، الطلبات، المواعيد، وجمع الـ Leads. إنت بس راقب واتابع.',
  },
]

const HowItWorks = () => {
  return (
    <section id="how-it-works" className="py-24 px-4 relative">
      {/* Background */}
      <div className="absolute bottom-0 right-1/4 w-[500px] h-[500px] bg-primary/5 rounded-full blur-[150px]"></div>
      
      <div className="max-w-7xl mx-auto relative z-10">
        {/* Section Header */}
        <div className="text-center mb-16">
          <div className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full bg-primary/10 border border-primary/20 mb-6">
            <svg className="w-4 h-4 text-primary" fill="currentColor" viewBox="0 0 20 20">
              <path fillRule="evenodd" d="M11.3 1.046A1 1 0 0112 2v5h4a1 1 0 01.82 1.573l-7 10A1 1 0 018 18v-5H4a1 1 0 01-.82-1.573l7-10a1 1 0 011.12-.38z" clipRule="evenodd" />
            </svg>
            <span className="text-primary-light text-sm font-medium">كيف يعمل</span>
          </div>
          <h2 className="text-3xl md:text-5xl font-black mb-4">
            <span className="gradient-text">3 خطوات</span> بس عشان تبدأ
          </h2>
          <p className="text-gray-400 text-lg max-w-2xl mx-auto">
            من التسجيل للشغل — العملية بسيطة وسريعة
          </p>
        </div>

        {/* Steps */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-8 relative">
          {/* Connector Line - Hidden on mobile */}
          <div className="hidden md:block absolute top-32 right-[20%] left-[20%] h-0.5 bg-gradient-to-l from-primary/40 via-primary/20 to-transparent"></div>

          {steps.map((step, index) => (
            <div key={index} className="relative text-center group">
              {/* Step Number & Icon */}
              <div className="relative mb-8 flex flex-col items-center">
                <div className="w-24 h-24 rounded-full bg-dark-card border-2 border-primary/30 flex items-center justify-center text-primary-light group-hover:border-primary group-hover:shadow-lg group-hover:shadow-primary/20 transition-all duration-300">
                  {step.icon}
                </div>
                {/* Step Number Badge */}
                <div className="absolute -top-2 -right-2 w-8 h-8 rounded-full bg-gradient-to-br from-primary to-gold-400 flex items-center justify-center text-dark font-black text-xs shadow-lg shadow-primary/30">
                  {step.number}
                </div>
              </div>
              
              {/* Content */}
              <h3 className="text-2xl font-bold text-white mb-3">{step.title}</h3>
              <p className="text-gray-400 leading-relaxed max-w-sm mx-auto">{step.description}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}

export default HowItWorks
