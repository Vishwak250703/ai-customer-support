import { useEffect, useState } from 'react'
import { useDropzone } from 'react-dropzone'
import {
  BookOpen, Plus, Trash2, Upload, Edit3, Check, X, FileText,
} from 'lucide-react'
import {
  getFAQs, createFAQ, updateFAQ, deleteFAQ,
  getDocuments, uploadDocument, deleteDocument,
} from '../../api/client'
import { FAQ, KBDocument } from '../../types'
import { cn } from '../../utils/cn'
import { useCan } from '../../store/useStore'
import toast from 'react-hot-toast'

const EMPTY = { question: '', answer: '', category: 'general', language: 'de', keywords: '' }

export function KnowledgeBaseEditor() {
  const canEdit = useCan('agent')
  const [lang, setLang] = useState('de')
  const [faqs, setFaqs] = useState<FAQ[]>([])
  const [docs, setDocs] = useState<KBDocument[]>([])
  const [tab, setTab] = useState<'faqs' | 'docs'>('faqs')
  const [editing, setEditing] = useState<string | null>(null)
  const [showAddFAQ, setShowAddFAQ] = useState(false)
  const [newFAQ, setNewFAQ] = useState(EMPTY)
  const [editForm, setEditForm] = useState<Partial<FAQ>>({})
  const [uploading, setUploading] = useState(false)

  const loadData = async () => {
    const [f, d] = await Promise.all([getFAQs(), getDocuments()])
    setFaqs(f)
    setDocs(d)
  }

  useEffect(() => { loadData() }, [])

  const handleCreateFAQ = async () => {
    if (!newFAQ.question.trim() || !newFAQ.answer.trim()) {
      toast.error('Question and answer are required')
      return
    }
    try {
      await createFAQ(newFAQ)
      toast.success('FAQ created and indexed!')
      setShowAddFAQ(false)
      setNewFAQ(EMPTY)
      loadData()
    } catch (e: any) {
      toast.error(e.message)
    }
  }

  const handleUpdateFAQ = async (id: string) => {
    try {
      await updateFAQ(id, editForm)
      toast.success('FAQ updated')
      setEditing(null)
      loadData()
    } catch {
      toast.error('Update failed')
    }
  }

  const handleDeleteFAQ = async (id: string) => {
    if (!confirm('Delete this FAQ?')) return
    try {
      await deleteFAQ(id)
      toast.success('FAQ deleted')
      loadData()
    } catch {
      toast.error('Delete failed')
    }
  }

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    accept: { 'application/pdf': ['.pdf'], 'text/plain': ['.txt', '.md'] },
    disabled: !canEdit,
    multiple: false,
    onDrop: async ([file]) => {
      if (!file) return
      setUploading(true)
      try {
        await uploadDocument(file, file.name)
        toast.success(`"${file.name}" uploaded and indexed!`)
        loadData()
      } catch (e) {
        toast.error(e instanceof Error ? e.message : 'Upload failed')
      } finally {
        setUploading(false)
      }
    },
  })

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-xl font-bold text-gray-900">Knowledge Base</h1>
        <div className="flex gap-2">
          <button
            onClick={() => setTab('faqs')}
            className={cn('btn-secondary', tab === 'faqs' && 'bg-brand-600 text-white border-brand-600 hover:bg-brand-700')}
          >
            FAQs ({faqs.length})
          </button>
          <button
            onClick={() => setTab('docs')}
            className={cn('btn-secondary', tab === 'docs' && 'bg-brand-600 text-white border-brand-600 hover:bg-brand-700')}
          >
            Documents ({docs.length})
          </button>
        </div>
      </div>

      {tab === 'faqs' && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-3">
            {canEdit && (
              <button onClick={() => { setNewFAQ({ ...EMPTY, language: lang }); setShowAddFAQ(!showAddFAQ) }} className="btn-primary">
                <Plus className="w-4 h-4" />
                Add FAQ
              </button>
            )}
            <select aria-label="Language" value={lang} onChange={(e) => setLang(e.target.value)} className="input-base !w-36">
              <option value="de">German</option>
              <option value="en">English</option>
            </select>
          </div>

          {showAddFAQ && (
            <div className="card p-4 border-brand-200 border-2 space-y-3">
              <input
                placeholder="Question"
                value={newFAQ.question}
                onChange={(e) => setNewFAQ({ ...newFAQ, question: e.target.value })}
                className="input-base"
              />
              <textarea
                placeholder="Answer"
                rows={3}
                value={newFAQ.answer}
                onChange={(e) => setNewFAQ({ ...newFAQ, answer: e.target.value })}
                className="input-base resize-none"
              />
              <input
                placeholder="Other ways customers ask this, separated by commas"
                value={newFAQ.keywords}
                onChange={(e) => setNewFAQ({ ...newFAQ, keywords: e.target.value })}
                className="input-base"
              />
              <div className="flex items-center gap-2">
                <input
                  placeholder="Category"
                  value={newFAQ.category}
                  onChange={(e) => setNewFAQ({ ...newFAQ, category: e.target.value })}
                  className="input-base"
                />
                <button onClick={handleCreateFAQ} className="btn-primary flex-shrink-0">
                  <Check className="w-4 h-4" />
                  Save
                </button>
                <button onClick={() => setShowAddFAQ(false)} className="btn-secondary flex-shrink-0">
                  <X className="w-4 h-4" />
                </button>
              </div>
            </div>
          )}

          {faqs.filter((f) => f.language === lang).map((faq) => (
            <div key={faq.id} className="card p-4">
              {editing === faq.id ? (
                <div className="space-y-2">
                  <input
                    value={editForm.question ?? faq.question}
                    onChange={(e) => setEditForm({ ...editForm, question: e.target.value })}
                    className="input-base"
                  />
                  <textarea
                    rows={3}
                    value={editForm.answer ?? faq.answer}
                    onChange={(e) => setEditForm({ ...editForm, answer: e.target.value })}
                    className="input-base resize-none"
                  />
                  <div className="flex gap-2">
                    <button onClick={() => handleUpdateFAQ(faq.id)} className="btn-primary">
                      <Check className="w-4 h-4" /> Save
                    </button>
                    <button onClick={() => setEditing(null)} className="btn-secondary">
                      <X className="w-4 h-4" /> Cancel
                    </button>
                  </div>
                </div>
              ) : (
                <div>
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex-1">
                      <p className="font-medium text-gray-900 text-sm">{faq.question}</p>
                      <p className="text-gray-600 text-sm mt-1">{faq.answer}</p>
                      <div className="flex items-center gap-2 mt-2">
                        <span className="text-xs bg-gray-100 text-gray-600 px-2 py-0.5 rounded-full">
                          {faq.category}
                        </span>
                        <span className="text-xs text-gray-500">Used {faq.hits} times</span>
                        {!faq.is_active && (
                          <span className="text-xs bg-red-100 text-red-600 px-2 py-0.5 rounded-full">
                            Inactive
                          </span>
                        )}
                      </div>
                    </div>
                    {canEdit && <div className="flex gap-1 flex-shrink-0">
                      <button
                        aria-label="Edit"
                        onClick={() => { setEditing(faq.id); setEditForm({}) }}
                        className="p-1.5 text-gray-400 hover:text-brand-600 transition-colors"
                      >
                        <Edit3 className="w-4 h-4" />
                      </button>
                      <button
                        aria-label="Delete"
                        onClick={() => handleDeleteFAQ(faq.id)}
                        className="p-1.5 text-gray-400 hover:text-red-500 transition-colors"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>}
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {tab === 'docs' && (
        <div className="space-y-4">
          {/* Upload zone */}
          <div
            {...getRootProps()}
            className={cn(
              'border-2 border-dashed rounded-xl p-8 text-center cursor-pointer transition-colors',
              isDragActive
                ? 'border-brand-400 bg-brand-50'
                : 'border-gray-200 hover:border-brand-300 hover:bg-gray-50',
            )}
          >
            <input {...getInputProps()} />
            <Upload className="w-8 h-8 text-gray-400 mx-auto mb-3" />
            {uploading ? (
              <p className="text-gray-600">Uploading and indexing…</p>
            ) : isDragActive ? (
              <p className="text-brand-600 font-medium">Drop the file here</p>
            ) : (
              <>
                <p className="text-gray-700 font-medium">{canEdit ? 'Drop a PDF, TXT or MD file here, or click to choose one' : 'Documents can be added with an account'}</p>
                <p className="text-gray-500 text-sm mt-1">Up to 5 MB</p>
              </>
            )}
          </div>

          {docs.map((doc) => (
            <div key={doc.id} className="card p-4 flex items-center gap-4">
              <div className="w-10 h-10 bg-blue-100 rounded-lg flex items-center justify-center flex-shrink-0">
                <FileText className="w-5 h-5 text-blue-600" />
              </div>
              <div className="flex-1">
                <p className="font-medium text-sm text-gray-900">{doc.title}</p>
                <p className="text-xs text-gray-500 mt-0.5">
                  {doc.chunk_count} chunks •{' '}
                  {doc.is_indexed ? (
                    <span className="text-green-600">Indexed</span>
                  ) : (
                    <span className="text-amber-600">Not indexed</span>
                  )}
                </p>
              </div>
              {canEdit && <button
                aria-label="Delete document"
                onClick={async () => {
                  if (!confirm('Delete this document?')) return
                  await deleteDocument(doc.id)
                  toast.success('Document deleted')
                  loadData()
                }}
                className="p-1.5 text-gray-400 hover:text-red-500 transition-colors"
              >
                <Trash2 className="w-4 h-4" />
              </button>}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
