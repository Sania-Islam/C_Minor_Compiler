.text
.balign 16
.globl main
main:
	endbr64
	movl $0, %ecx
	movl $1, %eax
.p2align 4
.Lbb2:
	cmpl $5, %eax
	jg .Lbb5
	cmpl $3, %eax
	setz %sil
	movzbl %sil, %esi
	movl %eax, %edx
	addl %ecx, %edx
	cmpl $0, %esi
	cmovz %edx, %ecx
	addl $1, %eax
	jmp .Lbb2
.Lbb5:
	cmpl $12, %ecx
	jnz .Lbb7
	movl $0, %eax
	jmp .Lbb8
.Lbb7:
	movl $1, %eax
.Lbb8:
	ret
.type main, @function
.size main, .-main
/* end function main */

.section .note.GNU-stack,"",@progbits
