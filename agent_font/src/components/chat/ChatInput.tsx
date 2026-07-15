import { useRef, useState } from 'react'
import {
  ArrowUp,
  FileSpreadsheet,
  FileText,
  FileType,
  Plus,
  Presentation,
  X,
} from 'lucide-react'
import { toast } from 'sonner'

import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

const ALLOWED_EXTENSIONS = new Set([
  '.pdf', '.docx', '.doc', '.pptx', '.ppt', '.xlsx', '.xls',
  '.txt', '.md', '.csv', '.json', '.xml', '.html', '.htm', '.epub', '.zip',
])

interface PendingFile {
  id: string
  file: File
}

interface ChatInputProps {
  onSend: (message: string, files: File[]) => void
  isLoading?: boolean
  onStop?: () => void
  disabled?: boolean
}

interface FileMeta {
  label: string
  icon: typeof FileText
  iconClass: string
}

function getFileMeta(filename: string): FileMeta {
  const ext = filename.split('.').pop()?.toLowerCase() ?? ''
  const map: Record<string, FileMeta> = {
    xlsx: { label: '电子表格', icon: FileSpreadsheet, iconClass: 'bg-emerald-600 text-white' },
    xls: { label: '电子表格', icon: FileSpreadsheet, iconClass: 'bg-emerald-600 text-white' },
    csv: { label: '电子表格', icon: FileSpreadsheet, iconClass: 'bg-emerald-600 text-white' },
    pdf: { label: 'PDF 文档', icon: FileText, iconClass: 'bg-red-500 text-white' },
    docx: { label: 'Word 文档', icon: FileType, iconClass: 'bg-blue-600 text-white' },
    doc: { label: 'Word 文档', icon: FileType, iconClass: 'bg-blue-600 text-white' },
    pptx: { label: '演示文稿', icon: Presentation, iconClass: 'bg-orange-500 text-white' },
    ppt: { label: '演示文稿', icon: Presentation, iconClass: 'bg-orange-500 text-white' },
    txt: { label: '文本文件', icon: FileText, iconClass: 'bg-muted-foreground text-background' },
    md: { label: 'Markdown', icon: FileText, iconClass: 'bg-muted-foreground text-background' },
  }
  return map[ext] ?? { label: '文件', icon: FileText, iconClass: 'bg-muted-foreground text-background' }
}

interface PendingFileCardProps {
  file: File
  onRemove: () => void
  disabled?: boolean
}

function PendingFileCard({ file, onRemove, disabled }: PendingFileCardProps) {
  const meta = getFileMeta(file.name)
  const Icon = meta.icon

  return (
    <div className="relative w-52 shrink-0 rounded-xl border bg-background p-3 pr-8 shadow-xs">
      <Button
        type="button"
        variant="ghost"
        size="icon-xs"
        className="absolute top-1.5 right-1.5 size-6 rounded-full bg-background/80"
        onClick={onRemove}
        disabled={disabled}
        aria-label={`移除 ${file.name}`}
      >
        <X className="size-3.5" />
      </Button>

      <div className="flex items-center gap-3">
        <div
          className={cn(
            'flex size-10 shrink-0 items-center justify-center rounded-lg',
            meta.iconClass,
          )}
        >
          <Icon className="size-5" />
        </div>
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-medium text-foreground">{file.name}</p>
          <p className="text-xs text-muted-foreground">{meta.label}</p>
        </div>
      </div>
    </div>
  )
}

export function ChatInput({
  onSend,
  isLoading,
  onStop,
  disabled,
}: ChatInputProps) {
  const [input, setInput] = useState('')
  const [pendingFiles, setPendingFiles] = useState<PendingFile[]>([])
  const fileInputRef = useRef<HTMLInputElement>(null)
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  const canSend = (input.trim().length > 0 || pendingFiles.length > 0) && !isLoading && !disabled

  const handleSend = () => {
    if (!canSend) {
      return
    }
    onSend(input.trim(), pendingFiles.map((item) => item.file))
    setInput('')
    setPendingFiles([])
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto'
    }
  }

  const handleKeyDown = (event: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      handleSend()
    }
  }

  const handleFileChange = (event: React.ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(event.target.files ?? [])
    event.target.value = ''
    if (files.length === 0) {
      return
    }

    const next: PendingFile[] = []
    for (const file of files) {
      const suffix = `.${file.name.split('.').pop()?.toLowerCase() ?? ''}`
      if (!ALLOWED_EXTENSIONS.has(suffix)) {
        toast.error(`不支持的文件类型: ${suffix}`)
        continue
      }
      next.push({ id: crypto.randomUUID(), file })
    }

    if (next.length > 0) {
      setPendingFiles((prev) => [...prev, ...next])
      textareaRef.current?.focus()
    }
  }

  const removePendingFile = (id: string) => {
    setPendingFiles((prev) => prev.filter((item) => item.id !== id))
  }

  return (
    <div className="border-t bg-background p-4">
      <div className="mx-auto max-w-3xl rounded-2xl border bg-background shadow-sm">
        {pendingFiles.length > 0 && (
          <div className="flex flex-wrap gap-2 border-b p-3">
            {pendingFiles.map((item) => (
              <PendingFileCard
                key={item.id}
                file={item.file}
                onRemove={() => removePendingFile(item.id)}
                disabled={isLoading || disabled}
              />
            ))}
          </div>
        )}

        <div className="flex items-end gap-2 p-3">
          <input
            ref={fileInputRef}
            type="file"
            multiple
            className="hidden"
            accept={Array.from(ALLOWED_EXTENSIONS).join(',')}
            onChange={handleFileChange}
          />

          <Button
            type="button"
            variant="ghost"
            size="icon"
            className="shrink-0 rounded-full"
            disabled={isLoading || disabled}
            onClick={() => fileInputRef.current?.click()}
            aria-label="添加附件"
          >
            <Plus />
          </Button>

          <textarea
            ref={textareaRef}
            value={input}
            onChange={(event) => {
              setInput(event.target.value)
              event.target.style.height = 'auto'
              event.target.style.height = `${Math.min(event.target.scrollHeight, 160)}px`
            }}
            onKeyDown={handleKeyDown}
            placeholder="有问题，尽管问"
            disabled={disabled}
            rows={1}
            className="field-sizing-content max-h-40 min-h-9 w-full flex-1 resize-none bg-transparent px-1 py-2 text-sm outline-none placeholder:text-muted-foreground disabled:cursor-not-allowed disabled:opacity-50"
          />

          {isLoading ? (
            <Button type="button" variant="secondary" className="shrink-0" onClick={onStop}>
              停止
            </Button>
          ) : (
            <Button
              type="button"
              size="icon"
              className="size-9 shrink-0 rounded-full"
              onClick={handleSend}
              disabled={!canSend}
              aria-label="发送"
            >
              <ArrowUp />
            </Button>
          )}
        </div>
      </div>
    </div>
  )
}
