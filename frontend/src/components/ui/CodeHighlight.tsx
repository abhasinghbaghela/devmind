import { Fragment } from 'react'

type TokenKind =
  | 'comment'
  | 'string'
  | 'keyword'
  | 'type'
  | 'number'
  | 'decorator'
  | 'function'
  | 'plain'

interface TokenPart {
  kind: TokenKind
  text: string
}

const KEYWORDS = new Set([
  'async',
  'await',
  'break',
  'case',
  'catch',
  'class',
  'const',
  'continue',
  'def',
  'default',
  'delete',
  'elif',
  'else',
  'enum',
  'except',
  'export',
  'extends',
  'false',
  'False',
  'finally',
  'for',
  'from',
  'function',
  'if',
  'implements',
  'import',
  'in',
  'interface',
  'is',
  'lambda',
  'let',
  'new',
  'None',
  'not',
  'null',
  'or',
  'and',
  'pass',
  'raise',
  'return',
  'self',
  'cls',
  'super',
  'switch',
  'throw',
  'true',
  'True',
  'try',
  'type',
  'typeof',
  'undefined',
  'var',
  'void',
  'while',
  'with',
  'yield',
  'as',
])

const TOKEN_CLASSES: Record<TokenKind, string> = {
  comment: 'text-zinc-500 italic',
  string: 'text-emerald-300',
  keyword: 'text-violet-300 font-medium',
  type: 'text-amber-300',
  number: 'text-orange-300',
  decorator: 'text-pink-300',
  function: 'text-sky-300',
  plain: 'text-zinc-200',
}

const TOKEN_REGEX =
  /(#.*$|\/\/.*$)|("""[\s\S]*?"""|'''[\s\S]*?'''|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`)|(@[A-Za-z_][A-Za-z0-9_.]*)|(\b\d+(?:\.\d+)?\b)|(\b[A-Za-z_][A-Za-z0-9_]*\b)/gm

function tokenizeCodeLine(line: string, language?: string): TokenPart[] {
  if (!line) {
    return [{ kind: 'plain', text: ' ' }]
  }

  const isPython = language === 'python' || language === 'py'
  const parts: TokenPart[] = []
  let lastIndex = 0
  TOKEN_REGEX.lastIndex = 0

  let match: RegExpExecArray | null
  while ((match = TOKEN_REGEX.exec(line)) !== null) {
    if (match.index > lastIndex) {
      parts.push({ kind: 'plain', text: line.slice(lastIndex, match.index) })
    }

    const [full, commentMatch, stringMatch, decoratorMatch, numberMatch, identMatch] = match
    if (commentMatch) {
      // Only treat '#' comments as comments in Python/shell/generic, '//' in JS/TS
      if (commentMatch.startsWith('//') && isPython) {
        parts.push({ kind: 'plain', text: full })
      } else {
        parts.push({ kind: 'comment', text: full })
      }
    } else if (stringMatch) {
      parts.push({ kind: 'string', text: full })
    } else if (decoratorMatch) {
      parts.push({ kind: 'decorator', text: full })
    } else if (numberMatch) {
      parts.push({ kind: 'number', text: full })
    } else if (identMatch) {
      const nextChar = line[match.index + full.length]
      if (KEYWORDS.has(identMatch)) {
        parts.push({ kind: 'keyword', text: full })
      } else if (nextChar === '(') {
        parts.push({ kind: 'function', text: full })
      } else if (/^[A-Z][A-Za-z0-9_]*$/.test(identMatch)) {
        parts.push({ kind: 'type', text: full })
      } else {
        parts.push({ kind: 'plain', text: full })
      }
    }

    lastIndex = match.index + full.length
  }

  if (lastIndex < line.length) {
    parts.push({ kind: 'plain', text: line.slice(lastIndex) })
  }

  return parts.length > 0 ? parts : [{ kind: 'plain', text: line }]
}

export function HighlightedCodeLine({
  line,
  language,
}: {
  line: string
  language?: string
}) {
  const tokens = tokenizeCodeLine(line, language)
  return (
    <>
      {tokens.map((token, idx) => (
        <Fragment key={idx}>
          <span className={TOKEN_CLASSES[token.kind]}>{token.text}</span>
        </Fragment>
      ))}
    </>
  )
}

export function HighlightedCodeBlock({
  code,
  language,
}: {
  code: string
  language?: string
}) {
  const lines = code.replace(/\n$/, '').split('\n')
  return (
    <code className="block font-mono text-xs leading-relaxed">
      {lines.map((line, idx) => (
        <div key={idx} className="whitespace-pre">
          <HighlightedCodeLine line={line} language={language} />
        </div>
      ))}
    </code>
  )
}
