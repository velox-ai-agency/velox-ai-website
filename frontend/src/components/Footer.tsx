const Footer = () => {
  return (
    <footer className="border-t border-gold-800/20 py-16 px-4 relative">
      {/* Background */}
      <div className="absolute bottom-0 left-1/2 -translate-x-1/2 w-[600px] h-[300px] bg-primary/5 rounded-full blur-[150px]"></div>
      
      <div className="max-w-7xl mx-auto relative z-10">
        <div className="grid grid-cols-1 md:grid-cols-4 gap-12 mb-12">
          {/* Brand */}
          <div className="md:col-span-2">
            <div className="flex items-center gap-3 mb-4">
              <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-primary to-gold-400 flex items-center justify-center shadow-lg shadow-primary/30">
                <svg className="w-6 h-6 text-dark" fill="currentColor" viewBox="0 0 24 24">
                  <path d="M13 2L3 14h9l-1 8 10-12h-9l1-8z" />
                </svg>
              </div>
              <span className="text-2xl font-black">
                <span className="gradient-text">Velox</span>
                <span className="text-white mr-1">AI</span>
              </span>
            </div>
            <p className="text-gray-400 leading-relaxed mb-6 max-w-md">
              منصة ذكاء اصطناعي بتقدملك شات بوت متكامل لإدارة شغلك على WhatsApp و Telegram — بيشتغل 24/7 ومش بيأخد إجازة. ثقة أكتر من 500 شركة في مصر والعالم العربي.
            </p>
            <div className="flex gap-3">
              {/* Social Icons */}
              <a href="#" className="w-10 h-10 rounded-full bg-primary/10 border border-primary/20 flex items-center justify-center text-primary-light hover:bg-primary/20 hover:border-primary/40 transition-all">
                <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 24 24">
                  <path d="M24 4.557c-.883.392-1.832.656-2.828.775 1.017-.609 1.798-1.574 2.165-2.724-.951.564-2.005.974-3.127 1.195-.897-.957-2.178-1.555-3.594-1.555-3.179 0-5.515 2.966-4.797 6.045-4.091-.205-7.719-2.165-10.148-5.144-1.29 2.213-.669 5.108 1.523 6.574-.806-.026-1.566-.247-2.229-.616-.054 2.281 1.581 4.415 3.949 4.89-.693.188-1.452.232-2.224.084.626 1.956 2.444 3.379 4.6 3.419-2.07 1.623-4.678 2.348-7.29 2.04 2.179 1.397 4.768 2.212 7.548 2.212 9.142 0 14.307-7.721 13.995-14.646.962-.695 1.797-1.562 2.457-2.549z"/>
                </svg>
              </a>
              <a href="#" className="w-10 h-10 rounded-full bg-primary/10 border border-primary/20 flex items-center justify-center text-primary-light hover:bg-primary/20 hover:border-primary/40 transition-all">
                <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 24 24">
                  <path d="M22.46 6c-.85.38-1.78.64-2.75.76 1-.6 1.76-1.55 2.12-2.68-.93.55-1.96.95-3.06 1.17-.88-.94-2.13-1.53-3.51-1.53-2.66 0-4.81 2.16-4.81 4.81 0 .38.04.75.13 1.1-4-.2-7.58-2.11-9.96-5.02-.42.72-.66 1.56-.66 2.46 0 1.68.85 3.16 2.14 4.02-.79-.02-1.53-.24-2.18-.6v.06c0 2.35 1.67 4.31 3.88 4.76-.4.1-.83.16-1.27.16-.31 0-.62-.03-.92-.08.63 1.96 2.45 3.39 4.6 3.43-1.68 1.32-3.8 2.1-6.1 2.1-.4 0-.79-.02-1.17-.07 2.17 1.39 4.76 2.21 7.53 2.21 9.04 0 14-7.5 14-14v-.64c.96-.69 1.79-1.56 2.45-2.55z"/>
                </svg>
              </a>
              <a href="#" className="w-10 h-10 rounded-full bg-primary/10 border border-primary/20 flex items-center justify-center text-primary-light hover:bg-primary/20 hover:border-primary/40 transition-all">
                <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 24 24">
                  <path d="M20.447 20.452h-3.554v-5.569c0-1.328-.027-3.037-1.852-3.037-1.853 0-2.136 1.445-2.136 2.939v5.667H9.351V9h3.414v1.561h.046c.477-.9 1.637-1.85 3.37-1.85 3.601 0 4.267 2.37 4.267 5.455v6.286zM5.337 7.433c-1.144 0-2.063-.926-2.063-2.065 0-1.138.92-2.063 2.063-2.063 1.14 0 2.064.925 2.064 2.063 0 1.139-.925 2.065-2.064 2.065zm1.782 13.019H3.555V9h3.564v11.452zM22.225 0H1.771C.792 0 0 .774 0 1.729v20.542C0 23.227.792 24 1.771 24h20.451C23.2 24 24 23.227 24 22.271V1.729C24 .774 23.2 0 22.222 0h.003z"/>
                </svg>
              </a>
              <a href="#" className="w-10 h-10 rounded-full bg-primary/10 border border-primary/20 flex items-center justify-center text-primary-light hover:bg-primary/20 hover:border-primary/40 transition-all">
                <svg className="w-5 h-5" fill="currentColor" viewBox="0 0 24 24">
                  <path d="M12 2.163c3.204 0 3.584.012 4.85.07 3.252.148 4.771 1.691 4.919 4.919.058 1.265.069 1.645.069 4.849 0 3.205-.012 3.584-.069 4.849-.149 3.225-1.664 4.771-4.919 4.919-1.266.058-1.644.07-4.85.07-3.204 0-3.584-.012-4.849-.07-3.26-.149-4.771-1.699-4.919-4.92-.058-1.265-.07-1.644-.07-4.849 0-3.204.013-3.583.07-4.849.149-3.227 1.664-4.771 4.919-4.919 1.266-.057 1.645-.069 4.849-.069zM12 0C8.741 0 8.333.014 7.053.072 2.695.272.273 2.69.073 7.052.014 8.333 0 8.741 0 12c0 3.259.014 3.668.072 4.948.2 4.358 2.618 6.78 6.98 6.98C8.333 23.986 8.741 24 12 24c3.259 0 3.668-.014 4.948-.072 4.354-.2 6.782-2.618 6.979-6.98.059-1.28.073-1.689.073-4.948 0-3.259-.014-3.667-.072-4.947-.196-4.354-2.617-6.78-6.979-6.98C15.668.014 15.259 0 12 0zm0 5.838a6.162 6.162 0 100 12.324 6.162 6.162 0 000-12.324zM12 16a4 4 0 110-8 4 4 0 010 8zm6.406-11.845a1.44 1.44 0 100 2.881 1.44 1.44 0 000-2.881z"/>
                </svg>
              </a>
            </div>
          </div>

          {/* Links */}
          <div>
            <h4 className="font-bold text-white mb-4 text-lg">المنتج</h4>
            <ul className="space-y-3">
              <li><a href="#features" className="text-gray-400 hover:text-primary-light transition-colors flex items-center gap-2">
                <svg className="w-3 h-3 text-primary/50" fill="currentColor" viewBox="0 0 20 20"><path fillRule="evenodd" d="M7.293 14.707a1 1 0 010-1.414L10.586 10 7.293 6.707a1 1 0 011.414-1.414l4 4a1 1 0 010 1.414l-4 4a1 1 0 01-1.414 0z" clipRule="evenodd" /></svg>
                المميزات
              </a></li>
              <li><a href="#pricing" className="text-gray-400 hover:text-primary-light transition-colors flex items-center gap-2">
                <svg className="w-3 h-3 text-primary/50" fill="currentColor" viewBox="0 0 20 20"><path fillRule="evenodd" d="M7.293 14.707a1 1 0 010-1.414L10.586 10 7.293 6.707a1 1 0 011.414-1.414l4 4a1 1 0 010 1.414l-4 4a1 1 0 01-1.414 0z" clipRule="evenodd" /></svg>
                الأسعار
              </a></li>
              <li><a href="#how-it-works" className="text-gray-400 hover:text-primary-light transition-colors flex items-center gap-2">
                <svg className="w-3 h-3 text-primary/50" fill="currentColor" viewBox="0 0 20 20"><path fillRule="evenodd" d="M7.293 14.707a1 1 0 010-1.414L10.586 10 7.293 6.707a1 1 0 011.414-1.414l4 4a1 1 0 010 1.414l-4 4a1 1 0 01-1.414 0z" clipRule="evenodd" /></svg>
                كيف يعمل
              </a></li>
              <li><a href="#" className="text-gray-400 hover:text-primary-light transition-colors flex items-center gap-2">
                <svg className="w-3 h-3 text-primary/50" fill="currentColor" viewBox="0 0 20 20"><path fillRule="evenodd" d="M7.293 14.707a1 1 0 010-1.414L10.586 10 7.293 6.707a1 1 0 011.414-1.414l4 4a1 1 0 010 1.414l-4 4a1 1 0 01-1.414 0z" clipRule="evenodd" /></svg>
                التكاملات
              </a></li>
              <li><a href="#" className="text-gray-400 hover:text-primary-light transition-colors flex items-center gap-2">
                <svg className="w-3 h-3 text-primary/50" fill="currentColor" viewBox="0 0 20 20"><path fillRule="evenodd" d="M7.293 14.707a1 1 0 010-1.414L10.586 10 7.293 6.707a1 1 0 011.414-1.414l4 4a1 1 0 010 1.414l-4 4a1 1 0 01-1.414 0z" clipRule="evenodd" /></svg>
                API
              </a></li>
            </ul>
          </div>

          <div>
            <h4 className="font-bold text-white mb-4 text-lg">الدعم</h4>
            <ul className="space-y-3">
              <li><a href="#" className="text-gray-400 hover:text-primary-light transition-colors flex items-center gap-2">
                <svg className="w-3 h-3 text-primary/50" fill="currentColor" viewBox="0 0 20 20"><path fillRule="evenodd" d="M7.293 14.707a1 1 0 010-1.414L10.586 10 7.293 6.707a1 1 0 011.414-1.414l4 4a1 1 0 010 1.414l-4 4a1 1 0 01-1.414 0z" clipRule="evenodd" /></svg>
                مركز المساعدة
              </a></li>
              <li><a href="#cta" className="text-gray-400 hover:text-primary-light transition-colors flex items-center gap-2">
                <svg className="w-3 h-3 text-primary/50" fill="currentColor" viewBox="0 0 20 20"><path fillRule="evenodd" d="M7.293 14.707a1 1 0 010-1.414L10.586 10 7.293 6.707a1 1 0 011.414-1.414l4 4a1 1 0 010 1.414l-4 4a1 1 0 01-1.414 0z" clipRule="evenodd" /></svg>
                تواصل معنا
              </a></li>
              <li><a href="#" className="text-gray-400 hover:text-primary-light transition-colors flex items-center gap-2">
                <svg className="w-3 h-3 text-primary/50" fill="currentColor" viewBox="0 0 20 20"><path fillRule="evenodd" d="M7.293 14.707a1 1 0 010-1.414L10.586 10 7.293 6.707a1 1 0 011.414-1.414l4 4a1 1 0 010 1.414l-4 4a1 1 0 01-1.414 0z" clipRule="evenodd" /></svg>
                سياسة الخصوصية
              </a></li>
              <li><a href="#" className="text-gray-400 hover:text-primary-light transition-colors flex items-center gap-2">
                <svg className="w-3 h-3 text-primary/50" fill="currentColor" viewBox="0 0 20 20"><path fillRule="evenodd" d="M7.293 14.707a1 1 0 010-1.414L10.586 10 7.293 6.707a1 1 0 011.414-1.414l4 4a1 1 0 010 1.414l-4 4a1 1 0 01-1.414 0z" clipRule="evenodd" /></svg>
                الشروط والأحكام
              </a></li>
            </ul>
          </div>
        </div>

        {/* Bottom */}
        <div className="border-t border-gold-800/20 pt-8 flex flex-col md:flex-row justify-between items-center gap-4">
          <p className="text-gray-500 text-sm">
            © 2024 Velox AI. جميع الحقوق محفوظة.
          </p>
          <div className="flex items-center gap-4">
            <p className="text-gray-500 text-sm flex items-center gap-1">
              صنع بـ ❤️ في مصر 🇪🇬
            </p>
            <span className="text-gray-700">|</span>
            <p className="text-gray-500 text-sm">
              Velox AI — مستقبل خدمة العملاء
            </p>
          </div>
        </div>
      </div>
    </footer>
  )
}

export default Footer
