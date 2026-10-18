import { Link } from 'react-router-dom'
import { getAllPosts } from '../lib/blog'

export default function BlogPage() {
  const posts = getAllPosts()

  return (
    <div className="min-h-screen bg-dark">
      <div className="max-w-4xl mx-auto px-4 py-20">
        <h1 className="text-4xl md:text-5xl font-bold text-white mb-4">
          Blog
        </h1>
        <p className="text-xl text-gray-400 mb-12">
          Insights on AI automation, workflow optimization, and operational excellence.
        </p>

        <div className="space-y-8">
          {posts.map((post) => (
            <Link
              key={post.slug}
              to={`/blog/${post.slug}`}
              className="block group"
            >
              <article className="border border-gray-800 rounded-xl p-6 md:p-8 hover:border-blue-500/50 transition-colors">
                <div className="flex items-center gap-3 mb-3">
                  <span className="text-xs font-medium text-blue-400 bg-blue-400/10 px-2 py-1 rounded">
                    {post.category}
                  </span>
                  <span className="text-sm text-gray-500">{post.date}</span>
                </div>
                <h2 className="text-2xl font-bold text-white group-hover:text-blue-400 transition-colors mb-2">
                  {post.title}
                </h2>
                <p className="text-gray-400">
                  {post.metaDescription}
                </p>
              </article>
            </Link>
          ))}
        </div>
      </div>
    </div>
  )
}
