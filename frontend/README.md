# Frontend (Phase 4)

Create when Phase 3 is done:

```powershell
npm create vite@latest . -- --template react-ts
npm install lightweight-charts
```

Components: `TradingChart.tsx` (entry band, SL, TP1/TP2 price lines), `SignalFeed.tsx`, `ThesisPanel.tsx`,
`NarrativeAuditCard.tsx`, `Performance.tsx`. Data via FastAPI `/signals` and `/ws`. Keep the TradingView attribution logo.
