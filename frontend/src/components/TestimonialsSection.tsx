const testimonials = [
  {
    name: 'أحمد محمود',
    role: 'صاحب مطعم',
    company: 'مطعم السلطان',
    avatar: '👨‍🍳',
    text: 'Velox AI غيّر شغلنا 100%. العملاء بيطلبوا من واتساب على مدار الساعة ومن غير ما حد يرد. الـ Bot بياخد الطلبات وبيأكدها لوحده!',
    rating: 5,
    metric: '+300% طلبات',
  },
  {
    name: 'سارة أحمد',
    role: 'مديرة عيادة',
    company: 'عيادة الشفاء',
    avatar: '👩‍⚕️',
    text: 'نظام حجز المواعيد الذكي وفر علينا كتير. المرضى بيحجزوا بأنفسهم والبوت بيأكد المواعيد. مفيش مواعيد فاضية تاني.',
    rating: 5,
    metric: '+85% حجوزات',
  },
  {
    name: 'محمد عبدالله',
    role: 'مدير مبيعات',
    company: 'تك تك سوليوشنز',
    avatar: '👨‍💼',
    text: 'جمع الـ Leads بقى أوتوماتيك بالكامل. الـ Bot بيتكلم مع العميل المحتمل ويجمع بياناته ويودية لـ CRM على طول. مفيش حاجة بتتضيع.',
    rating: 5,
    metric: '10x Leads',
  },
  {
    name: 'نورهان خالد',
    role: 'صاحبة متجر',
    company: 'متجر نورهان',
    avatar: '👩‍💻',
    text: 'أول مرة أشعر إن عندي فريق شغل كامل من غير ما أوظف حد. البوت بيرد على كل حاجة وبيحل مشاكل العملاء لوحده!',
    rating: 5,
    metric: '+200% مبيعات',
  },
  {
    name: 'كريم حسن',
    role: 'مدير عام',
    company: 'مجموعة الشروق',
    avatar: '🧑‍💼',
    text: 'إحنا كنا بنرد على 500 رسالة يومياً. دلوقتي البوت بيرد على 90% منهم. فريق خدمة العملاء بقى يركز على الحاجات الأهم.',
    rating: 5,
    metric: '-90% وقت الرد',
  },
  {
    name: 'فاطمة علي',
    role: 'صاحبة كافيه',
    company: 'كافيه كوين',
    avatar: '👩‍🍳',
    text: 'شات بوت Velox بقى جزء أساسي من شغلنا. العملاء بيحبوه لأنه سريع وبيفهمهم. والطلبات بتوصل صح كل مرة.',
    rating: 5,
    metric: '+150% رضا العملاء',
  },
]

const TestimonialsSection = () => {
  return (
    <section id="testimonials" className="py-24 px-4 relative">
      {/* Background */}
      <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[800px] h-[800px] bg-primary/5 rounded-full blur-[150px]"></div>
      
      <div className="max-w-7xl mx-auto relative z-10">
        {/* Section Header */}
        <div className="text-center mb-16">
          <div className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full bg-primary/10 border border-primary/20 mb-6">
            <svg className="w-4 h-4 text-primary" fill="currentColor" viewBox="0 0 20 20">
              <path d="M9.049 2.927c.3-.921 1.603-.921 1.902 0l1.07 3.292a1 1 0 00.95.69h3.462c.969 0 1.371 1.24.588 1.81l-2.8 2.034a1 1 0 00-.364 1.118l1.07 3.292c.3.921-.755 1.688-1.54 1.118l-2.8-2.034a1 1 0 00-1.175 0l-2.8 2.034c-.784.57-1.838-.197-1.539-1.118l1.07-3.292a1 1 0 00-.364-1.118L2.98 8.72c-.783-.57-.38-1.81.588-1.81h3.461a1 1 0 00.951-.69l1.07-3.292z" />
            </svg>
            <span className="text-primary-light text-sm font-medium">آراء العملاء</span>
          </div>
          <h2 className="text-3xl md:text-5xl font-black mb-4">
            شوف <span className="gradient-text">عملاءنا</span> بيقولوا إيه
          </h2>
          <p className="text-gray-400 text-lg max-w-2xl mx-auto">
            مئات الشركات بتستخدم Velox AI وزادت مبيعاتها بشكل ملحوظ
          </p>
        </div>

        {/* Testimonials Grid */}
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {testimonials.map((testimonial, index) => (
            <div
              key={index}
              className="glass-card rounded-2xl p-6 hover:border-primary/40 transition-all duration-300 hover:-translate-y-1 group"
            >
              {/* Stars */}
              <div className="flex gap-1 mb-4">
                {[...Array(testimonial.rating)].map((_, i) => (
                  <svg key={i} className="w-4 h-4 text-gold-400" fill="currentColor" viewBox="0 0 20 20">
                    <path d="M9.049 2.927c.3-.921 1.603-.921 1.902 0l1.07 3.292a1 1 0 00.95.69h3.462c.969 0 1.371 1.24.588 1.81l-2.8 2.034a1 1 0 00-.364 1.118l1.07 3.292c.3.921-.755 1.688-1.54 1.118l-2.8-2.034a1 1 0 00-1.175 0l-2.8 2.034c-.784.57-1.838-.197-1.539-1.118l1.07-3.292a1 1 0 00-.364-1.118L2.98 8.72c-.783-.57-.38-1.81.588-1.81h3.461a1 1 0 00.951-.69l1.07-3.292z" />
                  </svg>
                ))}
              </div>

              {/* Metric Badge */}
              <div className="inline-block px-3 py-1 rounded-full bg-primary/10 border border-primary/20 text-primary-light text-xs font-bold mb-4">
                {testimonial.metric}
              </div>

              {/* Quote */}
              <p className="text-gray-300 leading-relaxed mb-6 text-sm">
                "{testimonial.text}"
              </p>

              {/* Author */}
              <div className="flex items-center gap-3 pt-4 border-t border-gray-800">
                <div className="w-10 h-10 rounded-full bg-gradient-to-br from-primary/30 to-gold-500/20 flex items-center justify-center text-lg">
                  {testimonial.avatar}
                </div>
                <div>
                  <div className="font-bold text-white text-sm">{testimonial.name}</div>
                  <div className="text-xs text-gray-500">{testimonial.role} • {testimonial.company}</div>
                </div>
              </div>
            </div>
          ))}
        </div>

        {/* Summary Stats */}
        <div className="mt-16 grid grid-cols-2 md:grid-cols-4 gap-4 max-w-4xl mx-auto">
          <div className="text-center glass-card rounded-xl p-4">
            <div className="text-2xl font-black gradient-text">4.9/5</div>
            <div className="text-xs text-gray-500 mt-1">تقييم العملاء</div>
          </div>
          <div className="text-center glass-card rounded-xl p-4">
            <div className="text-2xl font-black gradient-text">+500</div>
            <div className="text-xs text-gray-500 mt-1">عميل سعيد</div>
          </div>
          <div className="text-center glass-card rounded-xl p-4">
            <div className="text-2xl font-black gradient-text">98%</div>
            <div className="text-xs text-gray-500 mt-1">نسبة الرضا</div>
          </div>
          <div className="text-center glass-card rounded-xl p-4">
            <div className="text-2xl font-black gradient-text">2 min</div>
            <div className="text-xs text-gray-500 mt-1">متوسط وقت الإعداد</div>
          </div>
        </div>
      </div>
    </section>
  )
}

export default TestimonialsSection
