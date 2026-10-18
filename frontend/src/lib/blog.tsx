import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

export interface BlogPost {
  slug: string
  title: string
  metaDescription: string
  date: string
  category: string
  content: string
}

// This will be populated by Vite's import.meta.glob at build time
const modules = import.meta.glob('/src/content/blog/*.md', { query: '?raw', import: 'default', eager: true })

export function getAllPosts(): BlogPost[] {
  const posts: BlogPost[] = []

  for (const path in modules) {
    const raw = modules[path] as string
    const slug = path.split('/').pop()?.replace('.md', '') || ''
    
    // Parse frontmatter
    const frontmatterMatch = raw.match(/^---\n([\s\S]*?)\n---\n([\s\S]*)$/)
    if (!frontmatterMatch) continue

    const frontmatter = frontmatterMatch[1]
    const content = frontmatterMatch[2]

    const titleMatch = frontmatter.match(/^title:\s*"?([^"\n]*)"?$/m)
    const descMatch = frontmatter.match(/^meta_description:\s*"?([^"\n]*)"?$/m)
    const dateMatch = frontmatter.match(/^date:\s*"?([^"\n]*)"?$/m)
    const categoryMatch = frontmatter.match(/^category:\s*"?([^"\n]*)"?$/m)

    posts.push({
      slug,
      title: titleMatch?.[1] || slug,
      metaDescription: descMatch?.[1] || '',
      date: dateMatch?.[1] || new Date().toISOString().split('T')[0],
      category: categoryMatch?.[1] || 'General',
      content,
    })
  }

  return posts.sort((a, b) => new Date(b.date).getTime() - new Date(a.date).getTime())
}

export function getPostBySlug(slug: string): BlogPost | undefined {
  return getAllPosts().find((post) => post.slug === slug)
}

export function MarkdownRenderer({ content }: { content: string }) {
  return (
    <div className="prose prose-invert prose-lg max-w-none">
      <ReactMarkdown remarkPlugins={[remarkGfm]}>{content}</ReactMarkdown>
    </div>
  )
}
