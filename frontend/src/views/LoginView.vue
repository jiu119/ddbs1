<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '@/stores/auth'
import { apiErrorMessage } from '@/api/http'
import { campuses, type CampusId } from '@/types/api'
const router=useRouter(), auth=useAuthStore(), loading=ref(false)
const form=reactive({home_campus_id:'NORTH' as CampusId,username:'',password:''})
async function submit(){if(!form.username.trim()||!form.password){ElMessage.warning('请填写用户名和密码');return};loading.value=true;try{await auth.login({...form,username:form.username.trim()});ElMessage.success('登录成功');router.replace('/books')}catch(e){ElMessage.error(apiErrorMessage(e))}finally{loading.value=false}}
</script>
<template><div class="login-page"><div class="login-left"><div class="brand light"><span class="brand-mark">D</span><div><b>DDBS</b><small>Distributed Library Platform</small></div></div><div class="login-hero"><div class="eyebrow">THREE-CAMPUS LIBRARY SYSTEM</div><h1>让三校区图书资源<br><em>连接在一起</em></h1><p>统一书目检索 · 跨校区馆藏 · 借阅与归还</p><div class="campus-pills"><span>北校区</span><i></i><span>东校区</span><i></i><span>南校区</span></div></div><small class="left-foot">TiDB · Vue 3 · REST API</small></div><div class="login-right"><div class="login-card"><div class="eyebrow">WELCOME BACK</div><h2>登录系统</h2><p>使用系统账户进入图书馆服务平台</p><el-form label-position="top" @submit.prevent="submit"><el-form-item label="账户所属校区"><el-select v-model="form.home_campus_id" class="full"><el-option v-for="c in campuses" :key="c.id" :label="c.name" :value="c.id"/></el-select></el-form-item><el-form-item label="用户名"><el-input v-model="form.username" size="large" autocomplete="username" placeholder="请输入用户名"/></el-form-item><el-form-item label="密码"><el-input v-model="form.password" type="password" show-password size="large" autocomplete="current-password" placeholder="请输入密码" @keyup.enter="submit"/></el-form-item><el-button type="primary" size="large" class="full" :loading="loading" @click="submit">登录 →</el-button></el-form><div class="hint">用户角色、home_campus_id、campus_scope 和 reader_id 均由后端登录接口返回，前端不模拟角色。</div></div><small class="copyright">© 2026 DDBS</small></div></div></template>
