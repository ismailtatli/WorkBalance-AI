import {afterEach,expect,it,vi} from 'vitest';
import {cleanup,render,screen} from '@testing-library/react';
import Scheduling from './Scheduling';
afterEach(()=>{cleanup();vi.unstubAllGlobals()});
it('refreshes the same work order and visit when changing operational pages',async()=>{
 let state='SCHEDULED';
 const order={id:1,reference:'WO-CONTEXT-01',status:'SCHEDULED',checklist:[]};
 const visit=()=>({id:1,status:state,work_order:order,machine:'CNC-014',summary:'Shared operational context',site:'Gebze',site_timezone:'Europe/Istanbul',technician:'Jamie Chen',booking:{id:1,status:'CONFIRMED',starts_at:'2026-11-12T08:00:00Z',ends_at:'2026-11-12T09:00:00Z'}});
 vi.stubGlobal('fetch',vi.fn(async(url:string)=>({ok:true,status:200,json:async()=>url==='/api/visits'?[visit()]:url==='/api/scheduling/orders'?[order]:[]})));
 const props={user:{id:2,name:'Manager',email:'manager@test.example',role:'SERVICE_MANAGER',customer_id:null},revision:0,onNotice:vi.fn(),onNavigate:vi.fn()};
 const {rerender}=render(<Scheduling {...props} page="results"/>);
 expect(await screen.findByText('Scheduled',{exact:true})).toBeInTheDocument();
 state='SUBMITTED';rerender(<Scheduling {...props} page="visits"/>);
 expect(await screen.findByRole('button',{name:'Review visit'})).toBeInTheDocument();
 expect(screen.getByText('WO-CONTEXT-01',{exact:true})).toBeInTheDocument();
});
