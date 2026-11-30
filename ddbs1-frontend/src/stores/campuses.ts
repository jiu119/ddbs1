import { ref } from 'vue'
import { defineStore } from 'pinia'
import { requestData } from '@/api/http'
import { campusName, type Campus, type CampusId } from '@/types/api'
export const useCampusStore = defineStore('campuses', () => {
  const items = ref<Campus[]>([])
  async function load() {
    try { const result = await requestData<{items:Campus[]}>({method:'GET',url:'/campuses'}); items.value = result.items || [] }
    catch { /* campus names fall back to the standard campus labels */ }
  }
  function name(id:string) { return items.value.find(c=>c.campus_id===id)?.campus_name || campusName(id) }
  function enabled(id:CampusId) { const campus=items.value.find(c=>c.campus_id===id); return !campus || campus.status==='ENABLED' }
  return {items,load,name,enabled}
})
