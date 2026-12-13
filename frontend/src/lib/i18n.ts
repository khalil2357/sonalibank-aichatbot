export type Lang = 'en' | 'bn'

const STRINGS = {
  en: {
    appName: 'Sonali Bank AI Assistant', bank: 'Sonali Bank PLC', newChat: 'New conversation',
    history: 'Conversations', noHistory: 'No conversations yet', clearAll: 'Clear all',
    welcomeTitle: 'How can we help you today?',
    welcomeBody: 'Ask about accounts, loans, cards, branches or ATMs. Verified Sonali Bank answers.',
    suggested: 'Suggested questions', placeholder: 'Type your question…', send: 'Send',
    thinking: 'Searching verified information', sources: 'Sources', lastVerified: 'Last verified',
    copy: 'Copy', copied: 'Copied', helpful: 'Helpful', notHelpful: 'Not helpful', thanks: 'Thank you for your feedback',
    disclaimer: 'Never share your PIN, OTP or password.',
    hotline: 'Hotline 16639', language: 'Language', viewSource: 'Open official source', close: 'Close',
    errorGeneric: 'The assistant could not respond. Please try again or call 16639.',
    rateLimited: 'You have sent many questions in a short time. Please wait a moment.',
    deleteConversation: 'Delete conversation', menu: 'Menu', charLimit: 'characters', you: 'You', assistant: 'Assistant',
    stop: 'Stop', sourceExcerpt: 'Excerpt from the source', noSources: 'No sources for this answer.',
  },
  bn: {
    appName: 'সোনালী ব্যাংক এআই সহায়ক', bank: 'সোনালী ব্যাংক পিএলসি', newChat: 'নতুন কথোপকথন',
    history: 'কথোপকথন', noHistory: 'এখনো কোনো কথোপকথন নেই', clearAll: 'সব মুছুন',
    welcomeTitle: 'আজ আমরা আপনাকে কীভাবে সাহায্য করতে পারি?',
    welcomeBody: 'অ্যাকাউন্ট, ঋণ, কার্ড, শাখা বা এটিএম সম্পর্কে জিজ্ঞাসা করুন। যাচাইকৃত তথ্যে উত্তর।',
    suggested: 'প্রস্তাবিত প্রশ্ন', placeholder: 'আপনার প্রশ্ন লিখুন…', send: 'পাঠান',
    thinking: 'যাচাইকৃত তথ্য খোঁজা হচ্ছে', sources: 'সূত্র', lastVerified: 'সর্বশেষ যাচাই',
    copy: 'কপি', copied: 'কপি হয়েছে', helpful: 'সহায়ক', notHelpful: 'সহায়ক নয়', thanks: 'মতামতের জন্য ধন্যবাদ',
    disclaimer: 'পিন, ওটিপি বা পাসওয়ার্ড কখনো শেয়ার করবেন না।',
    hotline: 'হটলাইন ১৬৬৩৯', language: 'ভাষা', viewSource: 'অফিসিয়াল সূত্র দেখুন', close: 'বন্ধ করুন',
    errorGeneric: 'সহায়ক উত্তর দিতে পারেনি। আবার চেষ্টা করুন অথবা ১৬৬৩৯ নম্বরে কল করুন।',
    rateLimited: 'অল্প সময়ে অনেক প্রশ্ন পাঠানো হয়েছে। অনুগ্রহ করে কিছুক্ষণ অপেক্ষা করুন।',
    deleteConversation: 'কথোপকথন মুছুন', menu: 'মেনু', charLimit: 'অক্ষর', you: 'আপনি', assistant: 'সহায়ক',
    stop: 'থামান', sourceExcerpt: 'সূত্রের অংশ', noSources: 'এই উত্তরের কোনো সূত্র নেই।',
  },
} as const

export type StringKey = keyof typeof STRINGS.en
export const t = (lang: Lang, key: StringKey): string => STRINGS[lang][key]

export function detectLang(text: string): Lang {
  const letters = [...text].filter((c) => /\p{L}/u.test(c))
  if (!letters.length) return 'en'
  const bn = letters.filter((c) => c >= 'ঀ' && c <= '৿').length
  return bn / letters.length >= 0.3 ? 'bn' : 'en'
}

export function formatTime(iso: string, lang: Lang): string {
  return new Date(iso).toLocaleTimeString(lang === 'bn' ? 'bn-BD' : 'en-GB', { hour: '2-digit', minute: '2-digit' })
}
