<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Refresh } from '@element-plus/icons-vue'
import { api, apiErrorMessage } from '@/api/http'
import { useAuthStore } from '@/stores/auth'
import { campuses, statusName, type CampusId } from '@/types/api'
import { useCampusStore } from '@/stores/campuses'

const route = useRoute(), auth = useAuthStore(), campusStore = useCampusStore()
const campusName = (id:string) => campusStore.name(id)
const page = computed(() => String(route.name || 'books'))
const title = computed(() => ({books:'书目查询', 'cross-campus':'跨校区馆藏', inventory:'馆藏管理', loans:'借阅与归还', reservations:'预约管理', transfers:'馆藏调拨', readers:'读者账户', campuses:'校区管理', stats:'业务统计', 'hot-ranks':'热门图书', system:'集群状态'} as Record<string,string>)[page.value] || '图书服务')
const loading = ref(false), saving = ref(false), rows = ref<any[]>([]), extra = ref<any>(null), pageInfo = ref<any>(null)
const campusOptions = computed(() => auth.user?.role === 'SYS_ADMIN' ? campuses : campuses.filter(c => auth.user?.campus_scope.includes(c.id)))
const enabledCampuses = computed(() => campuses.filter(c => campusStore.enabled(c.id)))
const selectedCampus = ref<CampusId>((auth.user?.campus_scope[0] || auth.user?.home_campus_id || 'NORTH') as CampusId)
const search = reactive({q:'',isbn:'',category:'',status:'',book_id:'',reader_id:'',page:1,page_size:20})
const borrowForm = reactive({campus_id: (auth.user?.home_campus_id || 'NORTH') as CampusId, reader_id: auth.user?.reader_id || '', copy_id:''})
const reserveForm = reactive({campus_id:'NORTH' as CampusId, book_id:''})
const inventoryForm = reactive({book_id:'',barcode:'',shelf_location:'',status:'AVAILABLE'})
const readerForm = reactive({home_campus_id:'NORTH' as CampusId,card_no:'',name:'',username:'',initial_password:'',email:'',phone:'',max_loans:10})
const bookForm = reactive({isbn:'',title:'',author:'',publisher:'',published_on:'',category:'',keywords:''})
const rankCampus = ref('')
const transferSource = (auth.user?.campus_scope[0] || auth.user?.home_campus_id || 'NORTH') as CampusId
const transferForm = reactive({copy_id:'',target_campus_id:campuses.find(c=>c.id!==transferSource)!.id,transfer_id:''})
const statsForm = reactive({from:'2026-11-01T00:00',to:'2026-12-01T00:00',campus_id:''})
const rankForm = reactive({period_start:'2026-11-01T00:00',period_end:'2026-12-01T00:00',limit:20})
const campusEdit = reactive({campus_name:'',status:'ENABLED',sort_order:0})
const readerLookupId = ref('')
const readerDetail = ref<any>(null)
const readerCreated = ref<any>(null)
const bookDetail = ref<any>(null)
const copyEdit = reactive({shelf_location:'',status:'AVAILABLE'})
const reservationReady = reactive({copy_id:'',expires_at:''})
const pageTitle = computed(() => title.value)
const statItems = computed(() => auth.user?.role==='SYS_ADMIN' ? [{label:'书目总数',value:extra.value?.total_books},{label:'馆藏总量',value:extra.value?.total_copies},{label:'当前可借',value:extra.value?.available_copies},{label:'未归还借阅',value:extra.value?.open_loans},{label:'有效预约',value:extra.value?.active_reservations}] : [{label:'借出次数',value:extra.value?.loan_count},{label:'归还次数',value:extra.value?.return_count},{label:'借阅读者数',value:extra.value?.unique_readers},{label:'当前未还',value:extra.value?.active_loans}])
function toIso(value:string){ if(!value) return ''; const d=new Date(value); return d.toISOString() }
function campusForUser(){ return selectedCampus.value }
function holdingsFor(item:any,id:CampusId){ return (item.campuses||[]).filter((holding:any)=>holding.campus_id===id) }
async function copyText(value:string){try{await navigator.clipboard.writeText(value);ElMessage.success('编号已复制')}catch{ElMessage.info(value)}}
async function showBook(row:any){const b=row.book||row;loading.value=true;try{bookDetail.value=await api<any>('GET',`/books/${b.book_id}`)}catch(e){ElMessage.error(apiErrorMessage(e))}finally{loading.value=false}}
watch(selectedCampus,(next)=>{ if(transferForm.target_campus_id===next) transferForm.target_campus_id=campuses.find(c=>c.id!==next)!.id; if(auth.user?.role==='LIBRARIAN') borrowForm.campus_id=next })
function setCampus(v:CampusId){ selectedCampus.value=v }
function setList(result:any){ rows.value=result?.items ?? []; pageInfo.value=result?.page_info ?? null; extra.value=result }
function changePage(next:number){search.page=next;load()}
async function load(){
 pageInfo.value=null
 loading.value=true
 try {
  const p=page.value
  if(p==='books'){const r=await api<any>('GET','/books',undefined,{q:search.q||undefined,isbn:search.isbn||undefined,category:search.category||undefined,page:search.page,page_size:search.page_size});setList(r)}
  else if(p==='cross-campus'){const r=await api<any>('GET','/inventory/search',undefined,{q:search.q||undefined,campus_id:search.status||undefined,page:search.page,page_size:search.page_size});setList(r)}
  else if(p==='inventory'){const r=await api<any>('GET',`/campuses/${campusForUser()}/inventory`,undefined,{status:search.status||undefined,book_id:search.book_id||undefined,page:search.page,page_size:search.page_size});setList(r)}
  else if(p==='loans'){const r=auth.user?.role==='READER' ? await api<any>('GET','/readers/me/loans',undefined,{status:search.status||undefined,page:search.page,page_size:search.page_size}) : await api<any>('GET',`/campuses/${campusForUser()}/loans`,undefined,{reader_id:search.reader_id||undefined,status:search.status||undefined,page:search.page,page_size:search.page_size});setList(r)}
  else if(p==='reservations'){const r=auth.user?.role==='READER' ? await api<any>('GET','/readers/me/reservations',undefined,{status:search.status||undefined,page:search.page,page_size:search.page_size}) : await api<any>('GET',`/campuses/${campusForUser()}/reservations`,undefined,{status:search.status||undefined,book_id:search.book_id||undefined,page:search.page,page_size:search.page_size});setList(r)}
  else if(p==='campuses'){const r=await api<any>('GET','/campuses');setList(r)}
  else if(p==='stats'){
   const params={from:toIso(statsForm.from),to:toIso(statsForm.to)}
   extra.value=auth.user?.role==='SYS_ADMIN' ? await api<any>('GET','/stats/overview',undefined,{...params,campus_id:statsForm.campus_id||undefined}) : await api<any>('GET',`/campuses/${campusForUser()}/stats/circulation`,undefined,params)
   rows.value=extra.value?.campuses ?? extra.value?.hot_books ?? []
  }
  else if(p==='hot-ranks'){extra.value=await api<any>('GET','/hot-ranks/current',undefined,{limit:20,campus_id:rankCampus.value||undefined});rows.value=extra.value.items||[]}
  else if(p==='system'){extra.value=await api<any>('GET','/nodes');rows.value=extra.value.stores||[]}
  else {rows.value=[];extra.value=null}
 }catch(e){ElMessage.error(apiErrorMessage(e))}finally{loading.value=false}
}
async function perform(label:string,fn:()=>Promise<any>){saving.value=true;try{await fn();ElMessage.success(`${label}成功`);await load()}catch(e){ElMessage.error(apiErrorMessage(e))}finally{saving.value=false}}
async function createBook(){if(!bookForm.isbn||!bookForm.title){ElMessage.warning('请填写 ISBN 和书名');return}await perform('新增书目',async()=>{await api('POST','/books',{...bookForm,published_on:bookForm.published_on||null,author:bookForm.author||null,publisher:bookForm.publisher||null,category:bookForm.category||null,keywords:bookForm.keywords||null},undefined,true);Object.assign(bookForm,{isbn:'',title:'',author:'',publisher:'',published_on:'',category:'',keywords:''})})}
async function editBook(row:any){const b=row.book||row;try{const title=await ElMessageBox.prompt('书名','修改书目',{inputValue:b.title});const author=await ElMessageBox.prompt('作者（可留空）','修改书目',{inputValue:b.author||''});const publisher=await ElMessageBox.prompt('出版社（可留空）','修改书目',{inputValue:b.publisher||''});const category=await ElMessageBox.prompt('分类（可留空）','修改书目',{inputValue:b.category||''});const keywords=await ElMessageBox.prompt('关键词（可留空）','修改书目',{inputValue:b.keywords||''});await perform('修改书目',()=>api('PATCH',`/books/${b.book_id}`,{title:title.value,author:author.value||null,publisher:publisher.value||null,category:category.value||null,keywords:keywords.value||null,version:b.version},undefined,true))}catch{}}
async function addInventory(){if(!inventoryForm.book_id||!inventoryForm.barcode){ElMessage.warning('请填写书目编号和副本条码');return}await perform('新增馆藏',async()=>{await api('POST',`/campuses/${campusForUser()}/inventory`,{...inventoryForm,shelf_location:inventoryForm.shelf_location||null},undefined,true);Object.assign(inventoryForm,{book_id:'',barcode:'',shelf_location:'',status:'AVAILABLE'})})}
async function editCopy(row:any){try{const shelf=await ElMessageBox.prompt('请输入架位','调整馆藏',{inputValue:row.shelf_location||''});const state=await ElMessageBox.confirm('将副本状态设为可借吗？选择取消可设为维护中。','调整馆藏',{confirmButtonText:'可借',cancelButtonText:'维护中',distinguishCancelAndClose:true}).then(()=> 'AVAILABLE').catch(e=>e==='cancel'?'MAINTENANCE':'');if(!state)return;await perform('更新馆藏',()=>api('PATCH',`/campuses/${row.campus_id}/inventory/${row.copy_id}`,{shelf_location:shelf.value||null,status:state,version:row.version},undefined,true))}catch{}}
async function borrow(){if(!borrowForm.copy_id){ElMessage.warning('请填写要借阅的副本编号');return}const readerId=auth.user?.role==='READER'?auth.user.reader_id:borrowForm.reader_id;if(!readerId){ElMessage.warning('请填写读者编号');return}await perform('办理借阅',()=>api('POST',`/campuses/${borrowForm.campus_id}/loans`,{reader_id:readerId,copy_id:borrowForm.copy_id},undefined,true));borrowForm.copy_id=''}
async function returnLoan(row:any){await ElMessageBox.confirm('确认办理这笔图书归还吗？','归还确认').then(()=>perform('归还',()=>api('POST',`/campuses/${row.campus_id}/loans/${row.loan_id}/return`,{},undefined,true))).catch(()=>{})}
async function createReservation(){if(!auth.user?.reader_id){ElMessage.error('当前账户未关联读者资料，请联系图书馆工作人员');return}if(!reserveForm.book_id){ElMessage.warning('请填写书目编号');return}await perform('提交预约',()=>api('POST',`/campuses/${reserveForm.campus_id}/reservations`,{reader_id:auth.user?.reader_id,book_id:reserveForm.book_id},undefined,true));reserveForm.book_id=''}
async function cancelReservation(row:any){await ElMessageBox.confirm('确认取消这笔预约吗？','取消预约').then(()=>perform('取消预约',()=>api('POST',`/campuses/${row.target_campus_id}/reservations/${row.reservation_id}/cancel`,{},undefined,true))).catch(()=>{})}
async function readyReservation(row:any){try{const copy=await ElMessageBox.prompt('请输入用于预留的副本编号','安排取书');await perform('安排取书',()=>api('POST',`/campuses/${row.target_campus_id}/reservations/${row.reservation_id}/ready`,{copy_id:copy.value},undefined,true))}catch{}}
async function fulfillReservation(row:any){await ElMessageBox.confirm('确认读者已取书，并办理借阅吗？','预约履约').then(()=>perform('预约履约',()=>api('POST',`/campuses/${row.target_campus_id}/reservations/${row.reservation_id}/fulfill`,{},undefined,true))).catch(()=>{})}
async function findReader(){if(!readerLookupId.value){ElMessage.warning('请输入读者编号');return}loading.value=true;try{const r=await api<any>('GET',`/readers/${readerLookupId.value}`);readerDetail.value=r.reader}catch(e){ElMessage.error(apiErrorMessage(e))}finally{loading.value=false}}
async function editReader(){if(!readerDetail.value)return;try{const email=await ElMessageBox.prompt('邮箱（可留空）','修改读者资料',{inputValue:readerDetail.value.email||''});const phone=await ElMessageBox.prompt('联系电话（可留空）','修改读者资料',{inputValue:readerDetail.value.phone||''});const max=await ElMessageBox.prompt('借阅额度','修改读者资料',{inputValue:String(readerDetail.value.max_loans)});const state=await ElMessageBox.confirm('将读者账户设为正常状态吗？选择取消可暂停账户。','修改读者资料',{confirmButtonText:'正常',cancelButtonText:'暂停',distinguishCancelAndClose:true}).then(()=> 'ACTIVE').catch(e=>e==='cancel'?'SUSPENDED':'');if(!state)return;await perform('更新读者资料',async()=>{await api('PATCH',`/readers/${readerDetail.value.reader_id}`,{email:email.value||null,phone:phone.value||null,max_loans:Number(max.value),status:state,version:readerDetail.value.version},undefined,true);await findReader()})}catch{}}
async function createReader(){if(!readerForm.card_no||!readerForm.name||!readerForm.username||!readerForm.initial_password){ElMessage.warning('请填写借阅证号、姓名、登录名和初始密码');return}await perform('创建读者账户',async()=>{readerCreated.value=await api<any>('POST','/readers',{...readerForm,email:readerForm.email||null,phone:readerForm.phone||null},undefined,true);Object.assign(readerForm,{card_no:'',name:'',username:'',initial_password:'',email:'',phone:'',max_loans:10})})}
async function updateCampus(row:any){try{const name=await ElMessageBox.prompt('校区名称','编辑校区',{inputValue:row.campus_name});const order=await ElMessageBox.prompt('显示顺序（数值越小越靠前）','编辑校区',{inputValue:String(row.sort_order)});const state=await ElMessageBox.confirm('确认启用该校区吗？选择取消则停用。','编辑校区',{confirmButtonText:'启用',cancelButtonText:'停用',distinguishCancelAndClose:true}).then(()=> 'ENABLED').catch(e=>e==='cancel'?'DISABLED':'');if(!state)return;await perform('更新校区',async()=>{await api('PATCH',`/campuses/${row.campus_id}`,{campus_name:name.value,sort_order:Number(order.value),status:state},undefined,true);await campusStore.load()})}catch{}}
async function createTransfer(){if(!transferForm.copy_id){ElMessage.warning('请填写副本编号');return}await perform('发起调拨',async()=>{const r=await api<any>('POST','/transfers',{copy_id:transferForm.copy_id,target_campus_id:transferForm.target_campus_id},undefined,true);transferForm.transfer_id=r.transfer.transfer_id;ElMessageBox.alert(`调拨已创建，编号：${r.transfer.transfer_id}`,'操作成功')})}
async function findTransfer(){if(!transferForm.transfer_id){ElMessage.warning('请输入调拨编号');return}loading.value=true;try{extra.value=await api<any>('GET',`/transfers/${transferForm.transfer_id}`);rows.value=[]}catch(e){ElMessage.error(apiErrorMessage(e))}finally{loading.value=false}}
async function transferAction(action:'receive'|'cancel'){if(!extra.value?.transfer?.transfer_id){ElMessage.warning('请先查询调拨记录');return}const id=extra.value.transfer.transfer_id;saving.value=true;try{await api('POST',`/transfers/${id}/${action}`,{},undefined,true);ElMessage.success(action==='receive'?'接收调拨成功':'取消调拨成功');extra.value=await api<any>('GET',`/transfers/${id}`)}catch(e){ElMessage.error(apiErrorMessage(e))}finally{saving.value=false}}
async function rebuildRanks(){await perform('更新热门榜单',()=>api('POST','/admin/hot-ranks/rebuild',{period_start:toIso(rankForm.period_start),period_end:toIso(rankForm.period_end),limit:rankForm.limit},undefined,true))}
watch(page,()=>{search.page=1;search.status='';search.q='';extra.value=null;pageInfo.value=null;bookDetail.value=null;load()})
onMounted(load)
</script>

<template>
 <div class="page-wrap">
  <div class="page-heading"><div><div class="eyebrow">LIBRARY SERVICE</div><h1>{{ pageTitle }}</h1><p>{{ page==='books'?'检索书目，查看图书信息与馆藏情况':page==='cross-campus'?'查看各校区图书数量与可借情况':page==='inventory'?'维护本校区馆藏副本与架位':page==='loans'?'办理借阅、归还并查看借阅记录':page==='reservations'?'提交预约或处理本校区预约队列':page==='transfers'?'办理馆藏副本跨校区调拨':page==='readers'?'创建读者资料与登录账户':page==='campuses'?'维护校区名称与启用状态':page==='stats'?'查看借阅与馆藏业务统计':page==='hot-ranks'?'查看近期热门图书排行':'查看数据库集群运行情况'}}</p></div><el-button v-if="!['readers','transfers'].includes(page)" :loading="loading" @click="load"><el-icon><Refresh /></el-icon>刷新</el-button></div>

  <template v-if="page==='books'">
   <el-card v-if="auth.user?.role==='SYS_ADMIN'" class="soft-card form-card"><template #header><b>新增书目</b></template><el-form inline><el-form-item label="ISBN"><el-input v-model="bookForm.isbn" placeholder="ISBN" /></el-form-item><el-form-item label="书名"><el-input v-model="bookForm.title" placeholder="书名" /></el-form-item><el-form-item label="作者"><el-input v-model="bookForm.author" placeholder="作者" /></el-form-item><el-form-item label="出版社"><el-input v-model="bookForm.publisher" placeholder="出版社" /></el-form-item><el-form-item label="出版日期"><el-date-picker v-model="bookForm.published_on" type="date" value-format="YYYY-MM-DD"/></el-form-item><el-form-item label="分类"><el-input v-model="bookForm.category" placeholder="分类" /></el-form-item><el-form-item label="关键词"><el-input v-model="bookForm.keywords" placeholder="关键词" /></el-form-item><el-button type="primary" :loading="saving" @click="createBook">添加书目</el-button></el-form></el-card>
   <el-card class="soft-card"><el-form inline @submit.prevent="load"><el-form-item label="书名 / 作者"><el-input v-model="search.q" clearable placeholder="输入关键词" @keyup.enter="load" /></el-form-item><el-form-item label="ISBN"><el-input v-model="search.isbn" clearable placeholder="ISBN" @keyup.enter="load" /></el-form-item><el-form-item label="分类"><el-input v-model="search.category" clearable placeholder="分类" @keyup.enter="load" /></el-form-item><el-button type="primary" @click="load">查询</el-button></el-form>
   <!--<el-table :data="rows" v-loading="loading"><el-table-column label="书名" min-width="180"><template #default="s"><b>{{s.row.book.title}}</b><div class="sub-text">{{s.row.book.author||'作者未知'}}</div></template></el-table-column><el-table-column label="ISBN" prop="book.isbn" min-width="140"/><el-table-column label="书目编号" min-width="180"><template #default="s"><el-button link @click="copyText(s.row.book.book_id)">复制编号</el-button></template></el-table-column><el-table-column label="分类" min-width="100"><template #default="s">{{s.row.book.category||'—'}}</template></el-table-column><el-table-column label="馆藏总量" prop="total_copies" width="100"/><el-table-column label="可借数量" prop="available_copies" width="100"/><el-table-column label="操作" min-width="150"><template #default="s"><el-button link type="primary" @click="showBook(s.row)">馆藏详情</el-button><el-button v-if="auth.user?.role==='SYS_ADMIN'" link type="primary" @click="editBook(s.row)">编辑</el-button></template></el-table-column><template #empty><el-empty description="暂无书目记录" /></template></el-table><div v-if="bookDetail" class="detail-panel"><el-descriptions :column="2" border><el-descriptions-item label="书名">{{bookDetail.book.title}}</el-descriptions-item><el-descriptions-item label="ISBN">{{bookDetail.book.isbn}}</el-descriptions-item><el-descriptions-item label="作者">{{bookDetail.book.author||'—'}}</el-descriptions-item><el-descriptions-item label="出版社">{{bookDetail.book.publisher||'—'}}</el-descriptions-item></el-descriptions><h4 class="subhead">各校区馆藏</h4><div class="holding-grid"><div v-for="h in bookDetail.holdings" :key="h.campus_id" class="holding"><b>{{campusName(h.campus_id)}}</b><span>馆藏 {{h.total}} · 可借 {{h.available}} · 在途 {{h.in_transit}}</span><span>架位：{{h.shelf_locations.join('、')||'暂无'}}</span></div></div></div>-->
   
   <el-table :data="rows" v-loading="loading">
     <el-table-column label="书名" min-width="180">
       <template #default="s">
         <b>{{ s.row?.book?.title ?? s.row?.title ?? '未知书名' }}</b>
         <div class="sub-text">
           {{ s.row?.book?.author ?? s.row?.author ?? '作者未知' }}
         </div>
       </template>
     </el-table-column>

     <el-table-column label="ISBN" min-width="140">
       <template #default="s">
         {{ s.row?.book?.isbn ?? s.row?.isbn ?? '—' }}
       </template>
     </el-table-column>

     <el-table-column label="书目编号" min-width="180">
       <template #default="s">
         <el-button
           link
           @click="copyText(s.row?.book?.book_id ?? s.row?.book_id)"
         >
           复制编号
         </el-button>
       </template>
     </el-table-column>

     <el-table-column label="分类" min-width="100">
       <template #default="s">
         {{ s.row?.book?.category ?? s.row?.category ?? '—' }}
       </template>
     </el-table-column>

     <el-table-column label="馆藏总量" prop="total_copies" width="100" />
     <el-table-column label="可借数量" prop="available_copies" width="100" />

     <el-table-column label="操作" min-width="150">
       <template #default="s">
         <el-button link type="primary" @click="showBook(s.row)">
           馆藏详情
         </el-button>
         <el-button
           v-if="auth.user?.role === 'SYS_ADMIN'"
           link
           type="primary"
           @click="editBook(s.row)"
         >
           编辑
         </el-button>
       </template>
     </el-table-column>

     <template #empty>
       <el-empty description="暂无书目记录" />
     </template>
   </el-table>

   <div v-if="bookDetail?.book" class="detail-panel">
     <el-descriptions :column="2" border>
       <el-descriptions-item label="书名">
         {{ bookDetail.book.title }}
       </el-descriptions-item>
       <el-descriptions-item label="ISBN">
         {{ bookDetail.book.isbn }}
       </el-descriptions-item>
       <el-descriptions-item label="作者">
         {{ bookDetail.book.author || '—' }}
       </el-descriptions-item>
       <el-descriptions-item label="出版社">
         {{ bookDetail.book.publisher || '—' }}
       </el-descriptions-item>
     </el-descriptions>

     <h4 class="subhead">各校区馆藏</h4>

     <div class="holding-grid">
       <div
         v-for="h in bookDetail.holdings"
         :key="h.campus_id"
         class="holding"
       >
         <b>{{ campusName(h.campus_id) }}</b>
         <span>
           馆藏 {{ h.total }} · 可借 {{ h.available }} · 在途 {{ h.in_transit }}
         </span>
         <span>
           架位：{{ h.shelf_locations?.join('、') || '暂无' }}
         </span>
       </div>
     </div>
   </div>
   </el-card>
  </template>

  <template v-else-if="page==='cross-campus'">
   <el-card class="soft-card"><el-form inline><el-form-item label="书名 / 作者"><el-input v-model="search.q" clearable placeholder="输入关键词" @keyup.enter="load"/></el-form-item><el-form-item label="查看校区"><el-select v-model="search.status" clearable placeholder="全部校区"><el-option v-for="c in campuses" :key="c.id" :label="campusName(c.id)" :value="c.id"/></el-select></el-form-item><el-button type="primary" @click="load">查询</el-button></el-form>
    <el-table :data="rows" v-loading="loading"><el-table-column label="图书" min-width="190"><template #default="s"><b>{{s.row.title}}</b><div class="sub-text">{{s.row.author||'作者未知'}}</div><el-button link size="small" @click="copyText(s.row.book_id)">复制书目编号</el-button></template></el-table-column><el-table-column v-for="c in campuses.filter(c=>!search.status||search.status===c.id)" :key="c.id" :label="campusName(c.id)" min-width="150"><template #default="s"><div v-for="h in holdingsFor(s.row,c.id)" :key="h.campus_id" class="holding"><span>总量 {{h.total}}</span><span class="available">可借 {{h.available}}</span><span>在途 {{h.in_transit}}</span></div></template></el-table-column><template #empty><el-empty description="没有找到相关图书" /></template></el-table>
   </el-card>
  </template>

  <template v-else-if="page==='inventory'">
   <el-card class="soft-card form-card"><template #header><b>新增馆藏副本</b></template><div class="scope-row"><span>管理校区</span><el-select v-model="selectedCampus" @change="load"><el-option v-for="c in campusOptions" :key="c.id" :label="campusName(c.id)" :value="c.id"/></el-select></div><el-form inline><el-form-item label="书目编号"><el-input v-model="inventoryForm.book_id" placeholder="书目 UUID"/></el-form-item><el-form-item label="副本条码"><el-input v-model="inventoryForm.barcode" placeholder="条码"/></el-form-item><el-form-item label="架位"><el-input v-model="inventoryForm.shelf_location" placeholder="如 A-01-02"/></el-form-item><el-button type="primary" :loading="saving" @click="addInventory">添加副本</el-button></el-form></el-card>
   <el-card class="soft-card"><el-form inline><el-form-item label="状态"><el-select v-model="search.status" clearable placeholder="全部状态"><el-option v-for="s in ['AVAILABLE','BORROWED','RESERVED','IN_TRANSIT','MAINTENANCE','LOST']" :key="s" :label="statusName(s)" :value="s"/></el-select></el-form-item><el-form-item label="书目编号"><el-input v-model="search.book_id" clearable/></el-form-item><el-button type="primary" @click="load">筛选</el-button></el-form><el-table :data="rows" v-loading="loading"><el-table-column label="条码" prop="barcode" min-width="130"/><el-table-column label="副本编号" min-width="190"><template #default="s"><el-button link @click="copyText(s.row.copy_id)">复制副本编号</el-button></template></el-table-column><el-table-column label="书目编号" min-width="190"><template #default="s"><el-button link @click="copyText(s.row.book_id)">复制书目编号</el-button></template></el-table-column><el-table-column label="状态" width="110"><template #default="s"><el-tag :type="s.row.status==='AVAILABLE'?'success':'info'">{{statusName(s.row.status)}}</el-tag></template></el-table-column><el-table-column label="架位" prop="shelf_location"/><el-table-column label="操作" width="100"><template #default="s"><el-button link type="primary" @click="editCopy(s.row)">调整</el-button></template></el-table-column><template #empty><el-empty description="暂无馆藏副本"/></template></el-table></el-card>
  </template>

  <template v-else-if="page==='loans'">
   <el-card v-if="auth.user?.role==='READER'" class="soft-card form-card"><template #header><b>借阅图书</b></template><p class="form-tip">可在任一启用校区借阅。请填写馆藏副本编号；也可以先在跨校区馆藏中查找图书，再向图书馆工作人员确认副本。</p><el-form inline><el-form-item label="借阅校区"><el-select v-model="borrowForm.campus_id"><el-option v-for="c in enabledCampuses" :key="c.id" :label="campusName(c.id)" :value="c.id"/></el-select></el-form-item><el-form-item label="副本编号"><el-input v-model="borrowForm.copy_id" placeholder="副本 UUID"/></el-form-item><el-button type="primary" :loading="saving" @click="borrow">确认借阅</el-button></el-form></el-card>
   <el-card v-else class="soft-card form-card"><template #header><b>协助读者办理借阅</b></template><div class="scope-row"><span>办理校区</span><el-select v-model="selectedCampus" @change="load"><el-option v-for="c in campusOptions" :key="c.id" :label="campusName(c.id)" :value="c.id"/></el-select></div><el-form inline><el-form-item label="读者编号"><el-input v-model="borrowForm.reader_id" placeholder="读者 UUID"/></el-form-item><el-form-item label="副本编号"><el-input v-model="borrowForm.copy_id" placeholder="副本 UUID"/></el-form-item><el-button type="primary" :loading="saving" @click="borrow">办理借阅</el-button></el-form></el-card>
   <el-card class="soft-card"><el-form inline><el-form-item label="借阅状态"><el-select v-model="search.status" clearable placeholder="全部"><el-option v-for="s in ['OPEN','OVERDUE','RETURNED']" :key="s" :label="statusName(s)" :value="s"/></el-select></el-form-item><el-form-item v-if="auth.user?.role==='LIBRARIAN'" label="读者编号"><el-input v-model="search.reader_id" clearable/></el-form-item><el-button type="primary" @click="load">查询</el-button></el-form><el-table :data="rows" v-loading="loading"><el-table-column label="读者" prop="reader_name_snapshot" min-width="110"/><el-table-column label="借阅校区" width="110"><template #default="s">{{campusName(s.row.campus_id)}}</template></el-table-column><el-table-column label="副本编号" prop="copy_id" min-width="180"/><el-table-column label="借出时间" min-width="170"><template #default="s">{{new Date(s.row.borrowed_at).toLocaleString()}}</template></el-table-column><el-table-column label="应还时间" min-width="170"><template #default="s">{{new Date(s.row.due_at).toLocaleString()}}</template></el-table-column><el-table-column label="状态" width="100"><template #default="s"><el-tag :type="s.row.status==='OVERDUE'?'danger':s.row.status==='RETURNED'?'info':'success'">{{statusName(s.row.status)}}</el-tag></template></el-table-column><el-table-column v-if="auth.user?.role==='LIBRARIAN'||auth.user?.role==='READER'" label="操作" width="100"><template #default="s"><el-button v-if="s.row.status!=='RETURNED'" link type="primary" @click="returnLoan(s.row)">办理归还</el-button></template></el-table-column><template #empty><el-empty description="暂无借阅记录"/></template></el-table></el-card>
  </template>

  <template v-else-if="page==='reservations'">
   <el-card v-if="auth.user?.role==='READER'" class="soft-card form-card"><template #header><b>预约图书</b></template><p class="form-tip">选择希望取书的校区并填写书目编号。预约成功后可在下方查看排队和取书状态。</p><el-form inline><el-form-item label="取书校区"><el-select v-model="reserveForm.campus_id"><el-option v-for="c in enabledCampuses" :key="c.id" :label="campusName(c.id)" :value="c.id"/></el-select></el-form-item><el-form-item label="书目编号"><el-input v-model="reserveForm.book_id" placeholder="书目 UUID"/></el-form-item><el-button type="primary" :loading="saving" @click="createReservation">提交预约</el-button></el-form></el-card>
   <el-card v-else class="soft-card form-card"><template #header><b>预约队列</b></template><div class="scope-row"><span>服务校区</span><el-select v-model="selectedCampus" @change="load"><el-option v-for="c in campusOptions" :key="c.id" :label="campusName(c.id)" :value="c.id"/></el-select></div><el-form inline><el-form-item label="预约状态"><el-select v-model="search.status" clearable><el-option v-for="s in ['WAITING','READY','FULFILLED','CANCELLED','EXPIRED']" :key="s" :label="statusName(s)" :value="s"/></el-select></el-form-item><el-form-item label="书目编号"><el-input v-model="search.book_id" clearable/></el-form-item><el-button type="primary" @click="load">查询队列</el-button></el-form></el-card>
   <el-card class="soft-card"><el-table :data="rows" v-loading="loading"><el-table-column label="预约编号" prop="reservation_id" min-width="190"/><el-table-column label="书目编号" prop="book_id" min-width="180"/><el-table-column label="取书校区" width="110"><template #default="s">{{campusName(s.row.target_campus_id)}}</template></el-table-column><el-table-column label="排队位置" width="90"><template #default="s">{{s.row.queue_position??'—'}}</template></el-table-column><el-table-column label="状态" width="100"><template #default="s"><el-tag>{{statusName(s.row.status)}}</el-tag></template></el-table-column><el-table-column label="取书截止" min-width="170"><template #default="s">{{s.row.expires_at?new Date(s.row.expires_at).toLocaleString():'—'}}</template></el-table-column><el-table-column label="操作" min-width="220"><template #default="s"><template v-if="auth.user?.role==='LIBRARIAN'"><el-button v-if="s.row.status==='WAITING'" link type="primary" @click="readyReservation(s.row)">安排取书</el-button><el-button v-if="s.row.status==='READY'" link type="success" @click="fulfillReservation(s.row)">办理取书</el-button></template><el-button v-if="s.row.status==='WAITING'||s.row.status==='READY'" link type="danger" @click="cancelReservation(s.row)">取消</el-button></template></el-table-column><template #empty><el-empty description="暂无预约记录"/></template></el-table></el-card>
  </template>

  <template v-else-if="page==='transfers'">
   <el-card class="soft-card form-card"><template #header><b>发起馆藏调拨</b></template><p class="form-tip">选择目标校区并填写当前可借副本编号。副本在调拨期间将显示为“调拨中”。</p><el-form inline><el-form-item label="副本编号"><el-input v-model="transferForm.copy_id" placeholder="副本 UUID"/></el-form-item><el-form-item label="目标校区"><el-select v-model="transferForm.target_campus_id"><el-option v-for="c in enabledCampuses.filter(c=>c.id!==selectedCampus)" :key="c.id" :label="campusName(c.id)" :value="c.id"/></el-select></el-form-item><el-button type="primary" :loading="saving" @click="createTransfer">发起调拨</el-button></el-form></el-card>
   <el-card class="soft-card"><template #header><b>查询与处理调拨</b></template><el-form inline><el-form-item label="调拨编号"><el-input v-model="transferForm.transfer_id" placeholder="调拨 UUID"/></el-form-item><el-button type="primary" :loading="loading" @click="findTransfer">查询</el-button></el-form><div v-if="extra?.transfer" class="detail-panel"><el-descriptions :column="2" border><el-descriptions-item label="调拨编号">{{extra.transfer.transfer_id}}</el-descriptions-item><el-descriptions-item label="状态">{{statusName(extra.transfer.status)}}</el-descriptions-item><el-descriptions-item label="源校区">{{campusName(extra.transfer.source_campus_id)}}</el-descriptions-item><el-descriptions-item label="目标校区">{{campusName(extra.transfer.target_campus_id)}}</el-descriptions-item><el-descriptions-item label="副本编号">{{extra.transfer.copy_id}}</el-descriptions-item><el-descriptions-item label="当前馆藏状态">{{statusName(extra.inventory?.status||'')}}</el-descriptions-item></el-descriptions><div class="action-row"><el-button v-if="extra.transfer.status==='IN_TRANSIT'&&auth.user?.campus_scope.includes(extra.transfer.target_campus_id)" type="success" @click="transferAction('receive')">确认接收</el-button><el-button v-if="extra.transfer.status==='IN_TRANSIT'&&auth.user?.campus_scope.includes(extra.transfer.source_campus_id)" type="danger" plain @click="transferAction('cancel')">取消调拨</el-button></div></div><el-empty v-else description="输入调拨编号后查询记录"/></el-card>
  </template>

  <template v-else-if="page==='readers'">
   <el-card class="soft-card form-card"><template #header><b>新建读者并开通账户</b></template><el-form label-position="top" class="form-grid"><el-form-item label="所属校区"><el-select v-model="readerForm.home_campus_id"><el-option v-for="c in enabledCampuses" :key="c.id" :label="campusName(c.id)" :value="c.id"/></el-select></el-form-item><el-form-item label="借阅证号"><el-input v-model="readerForm.card_no"/></el-form-item><el-form-item label="读者姓名"><el-input v-model="readerForm.name"/></el-form-item><el-form-item label="登录名"><el-input v-model="readerForm.username"/></el-form-item><el-form-item label="初始密码"><el-input v-model="readerForm.initial_password" type="password" show-password/></el-form-item><el-form-item label="借阅额度"><el-input-number v-model="readerForm.max_loans" :min="0"/></el-form-item><el-form-item label="邮箱"><el-input v-model="readerForm.email"/></el-form-item><el-form-item label="联系电话"><el-input v-model="readerForm.phone"/></el-form-item></el-form><el-button type="primary" :loading="saving" @click="createReader">创建读者账户</el-button></el-card>
   <el-alert title="创建成功后，系统会同时建立读者资料和读者登录账户。请将登录名及初始密码安全地交给读者。" type="info" :closable="false" show-icon /><el-card v-if="readerCreated" class="soft-card"><template #header><b>新读者账户已创建</b></template><el-descriptions :column="2" border><el-descriptions-item label="读者姓名">{{readerCreated.reader.name}}</el-descriptions-item><el-descriptions-item label="登录名">{{readerCreated.account.username}}</el-descriptions-item><el-descriptions-item label="读者编号">{{readerCreated.reader.reader_id}}</el-descriptions-item><el-descriptions-item label="所属校区">{{campusName(readerCreated.reader.home_campus_id)}}</el-descriptions-item></el-descriptions></el-card><el-card class="soft-card"><template #header><b>查询或维护读者资料</b></template><el-form inline><el-form-item label="读者编号"><el-input v-model="readerLookupId" placeholder="读者 UUID"/></el-form-item><el-button type="primary" :loading="loading" @click="findReader">查询</el-button></el-form><div v-if="readerDetail" class="detail-panel"><el-descriptions :column="2" border><el-descriptions-item label="姓名">{{readerDetail.name}}</el-descriptions-item><el-descriptions-item label="借阅证号">{{readerDetail.card_no}}</el-descriptions-item><el-descriptions-item label="所属校区">{{campusName(readerDetail.home_campus_id)}}</el-descriptions-item><el-descriptions-item label="状态">{{statusName(readerDetail.status)}}</el-descriptions-item><el-descriptions-item label="邮箱">{{readerDetail.email||'—'}}</el-descriptions-item><el-descriptions-item label="电话">{{readerDetail.phone||'—'}}</el-descriptions-item></el-descriptions><el-button class="action-row" type="primary" @click="editReader">编辑读者资料</el-button></div></el-card>
  </template>

  <template v-else-if="page==='campuses'">
   <el-card class="soft-card"><el-table :data="rows" v-loading="loading"><el-table-column label="校区" prop="campus_name"/><el-table-column label="校区代码" prop="campus_id"/><el-table-column label="排序" prop="sort_order" width="100"/><el-table-column label="状态" width="110"><template #default="s"><el-tag :type="s.row.status==='ENABLED'?'success':'info'">{{statusName(s.row.status)}}</el-tag></template></el-table-column><el-table-column label="操作" width="100"><template #default="s"><el-button link type="primary" @click="updateCampus(s.row)">编辑</el-button></template></el-table-column><template #empty><el-empty description="暂无校区信息"/></template></el-table></el-card>
  </template>

  <template v-else-if="page==='stats'">
   <el-card class="soft-card form-card"><template #header><b>统计时间范围</b></template><el-form inline><el-form-item label="开始时间"><el-date-picker v-model="statsForm.from" type="datetime" value-format="YYYY-MM-DDTHH:mm"/></el-form-item><el-form-item label="结束时间"><el-date-picker v-model="statsForm.to" type="datetime" value-format="YYYY-MM-DDTHH:mm"/></el-form-item><el-form-item v-if="auth.user?.role==='SYS_ADMIN'" label="统计范围"><el-select v-model="statsForm.campus_id" clearable placeholder="全部校区"><el-option v-for="c in campuses" :key="c.id" :label="campusName(c.id)" :value="c.id"/></el-select></el-form-item><el-button type="primary" :loading="loading" @click="load">生成统计</el-button></el-form></el-card>
   <div v-if="extra" class="stat-grid"><el-card v-for="item in statItems" :key="item.label" class="stat-card"><span>{{item.label}}</span><strong>{{item.value??0}}</strong></el-card></div>
   <el-card v-if="rows.length" class="soft-card"><template #header><b>{{auth.user?.role==='SYS_ADMIN'?'各校区馆藏概况':'热门借阅图书'}}</b></template><el-table :data="rows"><el-table-column v-if="auth.user?.role==='SYS_ADMIN'" label="校区"><template #default="s">{{campusName(s.row.campus_id)}}</template></el-table-column><el-table-column v-else label="书名" prop="title"/><el-table-column v-if="auth.user?.role==='SYS_ADMIN'" label="馆藏总量" prop="total_copies"/><el-table-column v-if="auth.user?.role==='SYS_ADMIN'" label="可借数量" prop="available_copies"/><el-table-column v-if="auth.user?.role==='SYS_ADMIN'" label="未归还" prop="open_loans"/><el-table-column v-if="auth.user?.role==='LIBRARIAN'" label="借阅次数" prop="loan_count"/></el-table></el-card>
  </template>

  <template v-else-if="page==='hot-ranks'">
   <el-card class="soft-card"><template #header><div class="card-header-row"><b>热门图书排行</b><el-select v-model="rankCampus" clearable placeholder="全部校区" style="width:150px" @change="load"><el-option v-for="c in campuses" :key="c.id" :label="campusName(c.id)" :value="c.id"/></el-select></div></template><div v-if="extra?.period_start" class="form-tip">统计周期：{{new Date(extra.period_start).toLocaleString()}} 至 {{new Date(extra.period_end).toLocaleString()}}</div><el-table :data="rows" v-loading="loading"><el-table-column label="排名" prop="rank_no" width="80"/><el-table-column label="书名" prop="title" min-width="200"/><el-table-column label="作者" prop="author"/><el-table-column label="借阅次数" prop="loan_count" width="110"/><template #empty><el-empty description="暂时还没有发布热门榜单"/></template></el-table></el-card>
   <el-card v-if="auth.user?.role==='SYS_ADMIN'" class="soft-card form-card"><template #header><b>生成热门榜单</b></template><el-form inline><el-form-item label="统计开始"><el-date-picker v-model="rankForm.period_start" type="datetime" value-format="YYYY-MM-DDTHH:mm"/></el-form-item><el-form-item label="统计结束"><el-date-picker v-model="rankForm.period_end" type="datetime" value-format="YYYY-MM-DDTHH:mm"/></el-form-item><el-form-item label="榜单数量"><el-input-number v-model="rankForm.limit" :min="1" :max="50"/></el-form-item><el-button type="primary" :loading="saving" @click="rebuildRanks">生成并发布</el-button></el-form></el-card>
  </template>

  <template v-else-if="page==='system'">
   <el-card class="soft-card" v-loading="loading"><template #header><div class="card-header-row"><b>集群运行概况</b><el-tag :type="extra?.status==='UP'?'success':extra?.status==='DEGRADED'?'warning':'danger'">{{extra?.status==='UP'?'运行正常':extra?.status==='DEGRADED'?'部分异常':extra?.status||'未获取'}}</el-tag></div></template><div v-if="extra" class="stat-grid"><div class="stat-card"><span>TiDB 版本</span><strong class="small-strong">{{extra.tidb_version}}</strong></div><div class="stat-card"><span>TiKV 节点</span><strong>{{extra.store_count}}</strong></div><div class="stat-card"><span>Region 总数</span><strong>{{extra.region_count}}</strong></div></div><p v-if="extra" class="form-tip">最近检查：{{new Date(extra.checked_at).toLocaleString()}}</p><el-table :data="rows"><el-table-column label="节点编号" prop="store_id"/><el-table-column label="运行状态" prop="status"><template #default="s"><el-tag :type="s.row.status==='Up'?'success':'warning'">{{s.row.status}}</el-tag></template></el-table-column><el-table-column label="Region 数量" prop="region_count"/></el-table></el-card>
  </template>
  <div v-if="pageInfo && !['stats','hot-ranks','system'].includes(page)" class="pagination"><el-pagination :current-page="search.page" :page-size="search.page_size" :total="pageInfo.total" layout="total, prev, pager, next" @current-change="changePage" /></div>
 </div>
</template>
