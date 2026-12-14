import {afterEach,expect,it,vi} from 'vitest';
import {cleanup,render,screen,waitFor} from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import Scheduling from './Scheduling';
afterEach(()=>{cleanup();vi.unstubAllGlobals()});
it('refreshes the same work order and visit when changing operational pages',async()=>{
 let state='SCHEDULED';
 const order={id:1,reference:'WO-CONTEXT-01',status:'SCHEDULED',checklist:[]};
 const visit=()=>({id:1,status:state,work_order:order,machine:'CNC-014',summary:'Shared operational context',site:'Gebze',site_timezone:'Europe/Istanbul',technician:'Jamie Chen',booking:{id:1,status:'CONFIRMED',starts_at:'2026-11-12T08:00:00Z',ends_at:'2026-11-12T09:00:00Z'}});
 vi.stubGlobal('fetch',vi.fn(async(url:string)=>({ok:true,status:200,json:async()=>url==='/api/visits'?[visit()]:url==='/api/scheduling/orders'?[order]:[]})));
 const props={user:{id:2,name:'Manager',email:'manager@test.example',role:'SERVICE_MANAGER',customer_id:null},revision:0,onNotice:vi.fn(),onNavigate:vi.fn()};
 const {rerender}=render(<Scheduling {...props} page="results"/>);
 expect(await screen.findByText("Planlandı",{exact:true})).toBeInTheDocument();
 state='SUBMITTED';rerender(<Scheduling {...props} page="visits"/>);
 expect(await screen.findByRole('button',{name:"Ziyareti incele"})).toBeInTheDocument();
 expect(screen.getByText('WO-CONTEXT-01',{exact:true})).toBeInTheDocument();
});

it('shows qualification attention outside dispatchable-order exceptions and opens manager review',async()=>{
 let affected=true;
 const visit={id:7,status:'SCHEDULED',work_order:{id:1,reference:'WO-REVIEW-01',status:'SCHEDULED',checklist:[]},machine:'CNC-014',summary:"Yeterlilik incelemesi",site:'Gebze',site_timezone:'Europe/Istanbul',technician:'Jamie Chen',booking:{id:9,status:'CONFIRMED'},events:[]};
 vi.stubGlobal('fetch',vi.fn(async(url:string)=>({ok:true,status:200,json:async()=>url==='/api/scheduling/qualification-attention'&&affected?[{booking_id:9,visit_id:7,reasons:['UNVERIFIED_SKILL'],required_until:'2026-11-12T09:00:00Z',visit}]:[]})));
 const props={user:{id:2,name:'Manager',email:'manager@test.example',role:'SERVICE_MANAGER',customer_id:null},revision:0,onNotice:vi.fn(),onNavigate:vi.fn()};
 const {rerender}=render(<Scheduling {...props} page="exceptions"/>);
 expect(await screen.findByRole('heading',{name:'Onaylı rezervasyonlar inceleme gerektiriyor'})).toBeInTheDocument();
 expect(screen.getByText("Zorunlu beceri doğrulanmamış.")).toBeInTheDocument();
 await userEvent.click(screen.getByRole('button',{name:"Rezervasyonu incele"}));
 expect(await screen.findByRole('button',{name:"Rezervasyonu iptal et ve takip iste"})).toBeInTheDocument();
 affected=false;
 rerender(<Scheduling {...props} page="technicians"/>);
 await screen.findByRole('heading',{name:"Teknisyen becerileri ve sertifikaları"});
 await waitFor(()=>expect(screen.queryByRole('region',{name:"Yeterlilik incelemesi"})).not.toBeInTheDocument());
});

it('does not request staff qualification attention for technicians',async()=>{
 const fetch=vi.fn(async(_url:string)=>({ok:true,status:200,json:async()=>[]}));
 vi.stubGlobal('fetch',fetch);
 render(<Scheduling page="my-visits" user={{id:3,name:"Teknisyen",email:'tech@test.example',role:'TECHNICIAN',customer_id:null}} revision={0} onNotice={vi.fn()} onNavigate={vi.fn()}/>);
 await screen.findByRole('button',{name:"Yenile"});
 expect(fetch.mock.calls.every((args:unknown[])=>args[0]!=='/api/scheduling/qualification-attention')).toBe(true);
});

it('shows Turkish operational reasons and clears restored bookings on refresh',async()=>{
 let affected=true;
 const visit={id:7,status:'SCHEDULED',work_order:{id:1,reference:'WO-RESOURCE-01',status:'SCHEDULED',checklist:[]},machine:'CNC-014',summary:'Resource review',site:'Gebze',site_timezone:'Europe/Istanbul',technician:"Teknisyen",booking:{id:9,status:'CONFIRMED'},events:[]};
 vi.stubGlobal('fetch',vi.fn(async(url:string)=>({ok:true,status:200,json:async()=>url==='/api/scheduling/qualification-attention'&&affected?[{booking_id:9,visit_id:7,reasons:['TRAVEL_INFEASIBLE'],reason_messages:['Servis ve yol süreleri komşu rezervasyonlara veya mesaiye sığmıyor.'],required_until:'2026-12-14T09:00:00Z',visit}]:[]})));
 const props={user:{id:2,name:'Manager',email:'manager@test.example',role:'SERVICE_MANAGER',customer_id:null},revision:0,onNotice:vi.fn(),onNavigate:vi.fn()};
 render(<Scheduling {...props} page="exceptions"/>);
 expect(await screen.findByText('Servis ve yol süreleri komşu rezervasyonlara veya mesaiye sığmıyor.')).toBeInTheDocument();
 await userEvent.click(screen.getByRole('button',{name:"Rezervasyonu incele"}));
 expect(await screen.findByRole('button',{name:"Rezervasyonu iptal et ve takip iste"})).toBeInTheDocument();
 await userEvent.click(screen.getByRole('button',{name:"Pencereyi kapat"}));
 affected=false;
 await userEvent.click(screen.getByRole('button',{name:"Yenile"}));
 await waitFor(()=>expect(screen.queryByRole('region',{name:"Yeterlilik incelemesi"})).not.toBeInTheDocument());
});

it('loads the current work order before planning a just-verified follow-up',async()=>{
 let orderReads=0;
 const order={id:1,version:5,reference:'WO-FOLLOW-UP',status:'AWAITING_REVIEW',checklist:['Service check'],
  requirements:[{skill_id:1,min_level:3,requires_certificate:true}],site:{timezone:'Europe/Istanbul'},
  appointment_start:'2026-12-14T08:00:00Z',appointment_end:'2026-12-14T11:00:00Z',duration_minutes:60,service_complexity:'STANDARD'};
 const visit={id:1,version:4,status:'SUBMITTED',work_order:order,machine:'CNC-014',summary:'Follow-up',
  site:'Gebze',site_timezone:'Europe/Istanbul',technician:"Teknisyen",booking:{id:1,status:'CONFIRMED'},events:[]};
 const current={...order,version:6,status:'FOLLOW_UP_REQUIRED'};
 const fetch=vi.fn(async(url:string,init?:RequestInit)=>{
  if(url==='/api/work-orders/1/planning') return {ok:false,status:409,json:async()=>({detail:'Planning request observed.'})};
  const data=url==='/api/visits/1/verify'?{...visit,version:5,status:'VERIFIED',work_order:current}:
   url==='/api/visits'?[visit]:url==='/api/scheduling/orders'?[++orderReads>=3?current:order]:
   url==='/api/skills'?[{id:1,name:'Skill'}]:[];
  return {ok:true,status:200,json:async()=>data};
 });
 vi.stubGlobal('fetch',fetch);
 render(<Scheduling page="visits" user={{id:2,name:'Manager',email:'manager@test.example',role:'SERVICE_MANAGER',customer_id:null}} revision={0} onNotice={vi.fn()} onNavigate={vi.fn()}/>);
 await userEvent.click(await screen.findByRole('button',{name:"Ziyareti incele"}));
 await userEvent.type(screen.getByLabelText("Doğrulama gerekçesi"),'Reviewed unresolved findings.');
 await userEvent.click(screen.getByRole('button',{name:"Doğrulamayı kaydet"}));
 await waitFor(()=>expect(orderReads).toBeGreaterThanOrEqual(2));
 await userEvent.click(await screen.findByRole('button',{name:"Bu iş emri altında takip planla"}));
 await userEvent.click(await screen.findByRole('button',{name:"Onayla ve otomatik ata"}));
 expect(await screen.findByRole('alert')).toHaveTextContent('Planning request observed.');
 const planning=fetch.mock.calls.find(([url])=>url==='/api/work-orders/1/planning');
 expect(planning?.[1]?.headers).toMatchObject({'If-Match':'"6"'});
});
