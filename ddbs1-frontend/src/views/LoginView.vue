<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { useAuthStore } from '@/stores/auth'
import { apiErrorMessage } from '@/api/http'
import { campuses, type CampusId } from '@/types/api'
const router=useRouter(),auth=useAuthStore(),loading=ref(false)
const form=reactive({home_campus_id:'NORTH' as CampusId,username:'',password:''})
async function submit(){if(!form.username.trim()||!form.password){ElMessage.warning('请填写用户名和密码');return}loading.value=true;try{await auth.login({...form,username:form.username.trim()});ElMessage.success('欢迎使用图书服务平台');router.replace('/books')}catch(e){ElMessage.error(apiErrorMessage(e))}finally{loading.value=false}}
</script>
<template><div class="login-page"><div class="login-left"><div class="brand light"><span class="brand-mark">阅</span><div><b>阅享</b><small>三校区图书服务</small></div></div><div class="login-hero"><div class="eyebrow">THREE-CAMPUS LIBRARY</div><h1>让好书跨越校区，<br><em>让阅读触手可及</em></h1><p>一个账户，畅享三校区图书资源与借阅服务。</p><div class="campus-pills"><span>北校区</span><i></i><span>东校区</span><i></i><span>南校区</span></div></div><small class="left-foot">统一书目 · 馆藏查询 · 借阅服务</small></div><div class="login-right"><div class="login-card"><div class="eyebrow">WELCOME</div><h2>欢迎登录</h2><p>请输入您的账户信息，开启图书馆服务</p><el-form label-position="top" @submit.prevent="submit"><el-form-item label="所属校区"><el-select v-model="form.home_campus_id" class="full" size="large"><el-option v-for="c in campuses" :key="c.id" :label="c.name" :value="c.id"/></el-select></el-form-item><el-form-item label="用户名"><el-input v-model="form.username" size="large" autocomplete="username" placeholder="请输入用户名"/></el-form-item><el-form-item label="密码"><el-input v-model="form.password" type="password" show-password size="large" autocomplete="current-password" placeholder="请输入密码" @keyup.enter="submit"/></el-form-item><el-button type="primary" size="large" class="full" :loading="loading" @click="submit">登录</el-button></el-form><div class="hint">如需开通读者账户，请联系图书馆工作人员。</div></div><small class="copyright">© 2026 阅享图书服务平台</small></div></div></template>
