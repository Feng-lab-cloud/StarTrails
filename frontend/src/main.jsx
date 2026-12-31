import React from 'react'
import { createRoot } from 'react-dom/client'
import Access from './components/Access'
import './styles.css'
import './cosmos.css'
import './console.css'
import './materials.css'
import './tasks.css'
import './access.css'
import './archives.css'

createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <Access />
  </React.StrictMode>,
)
