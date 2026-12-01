import { showConfirmDialog } from 'vant'
import 'vant/lib/style/base.css'
import 'vant/lib/dialog/index.css'
import 'vant/lib/overlay/index.css'
import 'vant/lib/popup/index.css'
import 'vant/lib/button/index.css'
import 'vant/lib/loading/index.css'
import './confirm.css'

export async function confirmNoteDeletion() {
  try {
    await showConfirmDialog({
      title: '\u5220\u9664\u5907\u6ce8',
      message: '\u786e\u5b9a\u5220\u9664\u672c\u9898\u5907\u6ce8\u548c\u5f53\u524d\u8349\u7a3f\uff1f',
      confirmButtonText: '\u786e\u8ba4\u5220\u9664',
      cancelButtonText: '\u53d6\u6d88',
      className: 'app-confirm-dialog',
      closeOnClickOverlay: false,
    })
    return true
  } catch {
    return false
  }
}

export async function confirmFeedbackRegeneration() {
  try {
    await showConfirmDialog({
      title: '重新生成点评？',
      message: '这会再次消耗模型 Token。生成成功后会替换当前点评。',
      confirmButtonText: '确认重新生成',
      cancelButtonText: '取消',
      className: 'app-confirm-dialog',
      closeOnClickOverlay: false,
    })
    return true
  } catch {
    return false
  }
}