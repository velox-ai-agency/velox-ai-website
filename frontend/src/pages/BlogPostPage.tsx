import { useParams, Link } from 'react-router-dom'
import { getPostBySlug, MarkdownRenderer } from '../lib/blog'

export default function BlogPostPage() {
  const { slug } = useParams<{ slug: string }>()
  const post = slug ? getPostBySlug(slug) : undefined

  if (!post) {
    return (
      <div className="min-h-screen bg-dark flex items-center justify-center">
        <div className="text-center">
          <h1 className="text-4xl font-bold text-white mb-4">Post not found</h1>
          <Link to="/blog" className="text-blue-400 hover:text-blue-300">
            ← Back to blog
          </Link>
        </div>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-dark">
      <div className="max-w-3xl mx-auto px-4 py-20">
        <Link to="/blog" className="text-blue-400 hover:text-blue-300 mb-8 inline-block">
          ← Back to blog
        </Link>

        <article>
          <div className="flex items-center gap-3 mb-4">
            <span className="text-xs font-medium text-blue-400 bg-blue-400/10 px-2 py-1 rounded">
              {post.category}
            </span>
            <span className="text-sm text-gray-500">{post.date}</span>
          </div>

          <h1 className="text-3xl md:text-4xl font-bold text-white mb-8">
            {post.title}
          </h1>

          <MarkdownRenderer content={post.content} />
        </article>

        <div className="border-t border-gray-800 mt-16 pt-8">
          <h3 className="text-xl font-bold text-white mb-4">
            Ready to automate your operations?
          </h3>
          <p className="text-gray-400 mb-6">
            Book a free 20-minute Process Audit — we'll identify your top 3 automation opportunities and estimate ROI.
          </p>
          <a
            href="/contact"
            className="inline-block bg-blue-600 hover:bg-blue-700 text-white font-medium px-6 py-3 rounded-lg transition-colors"
          >
            Book Free Audit
          </a>
        </div>
      </div>
    </div>
  )
}
