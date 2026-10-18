const pricingTiers = [
  {
    name: 'Starter',
    price: '2,500',
    description: 'مثالي للشركات الصغيرة والفردية',
    features: [
      'بوت واتساب واحد',
      '500 رسالة شهرياً',
      'ردود تلقائية أساسية',
      'إحصائيات بسيطة',
      'دعم عبر البريد',
    ],
    popular: false,
    icon: '🌱',
  },
  {
    name: 'Growth',
    price: '5,000',
    description: 'الأفضل للشركات المتوسطة',
    features: [
      'WhatsApp + Telegram',
      '5,000 رسالة شهرياً',
      'ردود ذكية AI',
      'حجز مواعيد تلقائي',
      'لوحة تحليلات متقدمة',
      'جمع الـ Leads',
      'دعم أولوية',
    ],
    popular: true,
    icon: '⚡',
  },
  {
    name: 'Pro',
    price: '10,000',
    description: 'للشركات الكبيرة والمؤسسات',
    features: [
      'كل قنوات التواصل',
      'رسائل غير محدودة',
      'AI متقدم مخصص',
      'API كامل',
      'تكامل مع CRM',
      'تقارير مفصلة',
      'مدير حساب مخصص',
      'دعم 24/7',
    ],
    popular: false,
    icon: '🏆',
  },
]

const PricingSection = () => {
  return (
    <section id="pricing" className="py-24 px-4 relative">
      {/* Background */}
      <div className="absolute bottom-0 right-1/4 w-[500px] h-[500px] bg-purple-500/5 rounded-full blur-[150px]"></div>
      <div className="absolute top-0 left-0 w-[400px] h-[400px] bg-primary/5 rounded-full blur-[120px]"></div>
      
      <div className="max-w-7xl mx-auto relative z-10">
        {/* Section Header */}
        <div className="text-center mb-16">
          <div className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full bg-primary/10 border border-primary/20 mb-6">
            <svg className="w-4 h-4 text-primary" fill="currentColor" viewBox="0 0 20 20">
              <path d="M4 4a2 2 0 00-2 2v4a2 2 0 002 2V6h10a2 2 0 00-2-2H4zm2 6a2 2 0 012-2h8a2 2 0 012 2v4a2 2 0 01-2 2H8a2 2 0 01-2-2v-4zm6 4a2 2 0 100-4 2 2 0 000 4z" />
            </svg>
            <span className="text-primary-light text-sm font-medium">الأسعار</span>
          </div>
          <h2 className="text-3xl md:text-5xl font-black mb-4">
            باقات <span className="gradient-text">مرنة</span> تناسب شغلك
          </h2>
          <p className="text-gray-400 text-lg max-w-2xl mx-auto">
            اختار الباقة المناسبة ليك — تقدر تلما في أي وقت من غير عقوبات
          </p>
        </div>

        {/* Pricing Cards */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-8 max-w-5xl mx-auto">
          {pricingTiers.map((tier, index) => (
            <div
              key={index}
              className={`relative rounded-2xl p-8 transition-all duration-300 hover:-translate-y-2 ${
                tier.popular
                  ? 'bg-gradient-to-b from-primary/20 to-dark-card border-2 border-primary shadow-2xl shadow-primary/20 scale-[1.02]'
                  : 'glass-card hover:border-primary/40'
              }`}
            >
              {/* Popular Badge */}
              {tier.popular && (
                <div className="absolute -top-4 left-1/2 -translate-x-1/2 px-5 py-1.5 bg-gradient-to-l from-primary to-gold-400 rounded-full text-sm font-bold text-dark shadow-lg shadow-primary/30">
                  الأكثر طلباً ⚡
                </div>
              )}

              {/* Plan Icon */}
              <div className="text-4xl mb-4">{tier.icon}</div>

              {/* Plan Info */}
              <div className="mb-8">
                <h3 className="text-2xl font-bold text-white mb-2">{tier.name}</h3>
                <p className="text-gray-400 text-sm mb-4">{tier.description}</p>
                <div className="flex items-baseline gap-1">
                  <span className="text-4xl md:text-5xl font-black gradient-text">{tier.price}</span>
                  <span className="text-gray-400 text-sm">ج.م / شهرياً</span>
                </div>
              </div>

              {/* Features List */}
              <ul className="space-y-4 mb-8">
                {tier.features.map((feature, fIndex) => (
                  <li key={fIndex} className="flex items-center gap-3">
                    <div className="w-5 h-5 rounded-full bg-primary/20 flex items-center justify-center flex-shrink-0">
                      <svg className="w-3 h-3 text-primary-light" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={3} d="M5 13l4 4L19 7" />
                      </svg>
                    </div>
                    <span className="text-gray-300 text-sm">{feature}</span>
                  </li>
                ))}
              </ul>

              {/* CTA Button */}
              <button
                className={`w-full py-4 rounded-xl font-bold text-lg transition-all duration-300 ${
                  tier.popular
                    ? 'btn-primary text-dark hover:scale-[1.02]'
                    : 'btn-secondary text-primary-light hover:bg-primary/10'
                }`}
              >
                ابدأ الآن
              </button>
            </div>
          ))}
        </div>

        {/* Money Back Guarantee */}
        <div className="text-center mt-16">
          <div className="inline-flex items-center gap-3 glass-card rounded-full px-6 py-3">
            <svg className="w-5 h-5 text-green-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m5.618-4.016A11.955 11.955 0 0112 2.944a11.955 11.955 0 01-8.618 3.04A12.02 12.02 0 003 9c0 5.591 3.824 10.29 9 11.622 5.176-1.332 9-6.03 9-11.622 0-1.042-.133-2.052-.382-3.016z" />
            </svg>
            <span className="text-gray-300 font-medium">ضمان استرداد كامل خلال 14 يوم — من غير أسئلة</span>
          </div>
        </div>
      </div>
    </section>
  )
}

export default PricingSection
