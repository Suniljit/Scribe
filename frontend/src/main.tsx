import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import { LibraryGate } from './components/LibraryGate.tsx'
import { NoteBox } from './components/NoteBox.tsx'
import { ThemeProvider } from './lib/theme.tsx'

// The app opens a second, small window for notes during a call.
const noteFor = new URLSearchParams(window.location.search).get('note')

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ThemeProvider>
      {noteFor ? (
        <NoteBox recordingId={noteFor} />
      ) : (
        <LibraryGate>
          <App />
        </LibraryGate>
      )}
    </ThemeProvider>
  </StrictMode>,
)
