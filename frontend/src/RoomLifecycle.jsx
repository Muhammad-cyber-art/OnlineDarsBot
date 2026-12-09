import React from 'react';
export default function RoomLifecycle({ended,managed,busy,onReopen}){
 if(!ended)return null;
 return <section className="card lesson-ended">
  <h2>Dars yakunlangan</h2>
  <p>Avvalgi a’zolar, rollar va guruh sozlamalari shu xonada saqlangan.</p>
  {managed?<><p>Darsni qayta ochsangiz, avval qo‘shilganlar yangi taklifsiz yana kira oladi.</p>
   <button disabled={busy} onClick={onReopen}>Darsni qayta faollashtirish</button></>:
   <p>O‘qituvchi yoki administrator darsni qayta ochgach, shu xonaga qayta kiring. Yangi taklif kerak emas. Holatni “Yangilash” orqali tekshirishingiz mumkin.</p>}
 </section>;
}
