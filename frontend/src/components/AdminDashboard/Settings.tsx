import { useState } from 'react'
import { Save, Eye, EyeOff } from 'lucide-react'
import toast from 'react-hot-toast'

export function SettingsPage() {
  const [showKey, setShowKey] = useState(false)

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault()
    toast.success('Settings saved (restart required for some changes)')
  }

  return (
    <div className="max-w-2xl">
      <h1 className="text-xl font-bold text-gray-900 mb-6">Settings</h1>

      <form onSubmit={handleSave} className="space-y-6">
        {/* Business */}
        <div className="card p-5">
          <h2 className="font-semibold text-gray-800 mb-4">Business</h2>
          <div className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Business Name</label>
              <input type="text" className="input-base" defaultValue="My Business" />
            </div>
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Business Hours Start</label>
                <input type="number" min={0} max={23} className="input-base" defaultValue={9} />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Business Hours End</label>
                <input type="number" min={0} max={23} className="input-base" defaultValue={17} />
              </div>
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Timezone</label>
              <input type="text" className="input-base" defaultValue="UTC" />
            </div>
          </div>
        </div>

        {/* AI */}
        <div className="card p-5">
          <h2 className="font-semibold text-gray-800 mb-4">AI Configuration</h2>
          <div className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Confidence Threshold</label>
              <div className="flex items-center gap-3">
                <input type="range" min={0} max={1} step={0.05} defaultValue={0.7} className="flex-1" />
                <span className="text-sm text-gray-600 w-10">70%</span>
              </div>
              <p className="text-xs text-gray-400 mt-1">
                Below this threshold, the bot will escalate to a human agent.
              </p>
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">AI Model</label>
              <select className="input-base">
                <option value="claude-sonnet-4-6">Claude Sonnet 4.6 (Recommended)</option>
                <option value="claude-haiku-4-5-20251001">Claude Haiku 4.5 (Faster)</option>
              </select>
            </div>
          </div>
        </div>

        {/* WhatsApp */}
        <div className="card p-5">
          <h2 className="font-semibold text-gray-800 mb-4">WhatsApp Integration</h2>
          <div className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">WhatsApp Token</label>
              <div className="relative">
                <input
                  type={showKey ? 'text' : 'password'}
                  className="input-base pr-10"
                  placeholder="EAAxxxxxxxx..."
                />
                <button
                  type="button"
                  onClick={() => setShowKey(!showKey)}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400"
                >
                  {showKey ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Phone ID</label>
              <input type="text" className="input-base" placeholder="1234567890" />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Verify Token</label>
              <input type="text" className="input-base" placeholder="my_verify_token" />
            </div>
            <div className="bg-blue-50 rounded-lg p-3 text-sm text-blue-700">
              Webhook URL: <code className="font-mono">{window.location.origin}/api/v1/whatsapp/webhook</code>
            </div>
          </div>
        </div>

        <button type="submit" className="btn-primary">
          <Save className="w-4 h-4" />
          Save Settings
        </button>
      </form>
    </div>
  )
}
